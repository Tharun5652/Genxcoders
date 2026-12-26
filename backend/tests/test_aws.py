"""End-to-end checks of sign-in, roles and files with simulated Cognito and S3.

Needs PostgREST on POSTGREST_URL over an empty migrated database; skipped otherwise.
"""
import os
import unittest

READY = bool(os.environ.get("POSTGREST_URL") and os.environ.get("POSTGREST_JWT_SECRET"))
PASSWORD = "Sample-Pass-1"


@unittest.skipUnless(READY, "needs a local PostgREST")
class AwsFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.update(AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test",
                          AWS_REGION="ap-south-1", FILES_BUCKET="files",
                          MEDIA_BASE_URL="https://site.test/media")
        import boto3
        from moto import mock_aws
        cls.mock = mock_aws()
        cls.mock.start()
        cognito = boto3.client("cognito-idp", region_name="ap-south-1")
        pool = cognito.create_user_pool(
            PoolName="t", UsernameAttributes=["email"],
            AutoVerifiedAttributes=["email"])["UserPool"]["Id"]
        os.environ["COGNITO_USER_POOL_ID"] = pool
        os.environ["COGNITO_CLIENT_ID"] = cognito.create_user_pool_client(
            UserPoolId=pool, ClientName="web",
            ReadAttributes=["email", "email_verified", "name"],
            ExplicitAuthFlows=["ALLOW_USER_PASSWORD_AUTH"])["UserPoolClient"]["ClientId"]
        cls.cognito, cls.pool = cognito, pool
        cls.s3 = boto3.client("s3", region_name="ap-south-1")
        cls.s3.create_bucket(Bucket="files", CreateBucketConfiguration={
            "LocationConstraint": "ap-south-1"})

        from moto.utilities.utils import load_resource
        from app.core import aws
        keys = load_resource("cognitoidp/resources/jwks-public.json")["keys"]
        aws._signing_key = lambda kid: next((k for k in keys if k["kid"] == kid), None)

        from fastapi.testclient import TestClient
        from app.main import app
        from app.core.config import service_client
        cls.aws, cls.http, cls.db = aws, TestClient(app, raise_server_exceptions=False), service_client()
        for name, role in (("boss", 1), ("clerk", 4)):
            email = f"{name}@example.com"
            uid = aws.create_user(email, name, PASSWORD)
            cls.db.table("profiles").insert(
                {"id": uid, "email": email, "full_name": name, "role_id": role}).execute()
            setattr(cls, name, cls.login(email))

    @classmethod
    def tearDownClass(cls):
        cls.db.table("profiles").delete().like("email", "%@example.com").execute()
        cls.mock.stop()

    @classmethod
    def login(cls, email, password=PASSWORD):
        r = cls.http.post("/api/auth/sign-in", json={"email": email, "password": password})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    def test_sign_in(self):
        self.assertEqual(self.http.get("/api/auth/me", headers=self.boss).json()["role"], "super_admin")
        bad = self.http.post("/api/auth/sign-in", json={"email": "boss@example.com", "password": "no"})
        self.assertEqual(bad.status_code, 401)

    def test_existing_profile_id_is_kept(self):
        """A person moved from Supabase keeps their old profile id and role."""
        old = "11111111-1111-4111-8111-111111111111"
        self.aws.create_user("moved@example.com", "Moved", PASSWORD)
        self.db.table("profiles").insert({"id": old, "email": "moved@example.com",
                                          "full_name": "Moved", "role_id": 2}).execute()
        me = self.http.get("/api/auth/me", headers=self.login("moved@example.com")).json()
        self.assertEqual((me["id"], me["role"]), (old, "admin"))

    def test_bad_tokens_refused(self):
        from app.core.aws import _db_token, recovery_ticket
        for token in ("x", _db_token("service_role"), _db_token("authenticated", "a"),
                      recovery_ticket("boss@example.com", "123456"),
                      self.boss["Authorization"][7:-6] + "AAAAAA"):
            r = self.http.get("/api/products", headers={"Authorization": f"Bearer {token}"})
            self.assertEqual(r.status_code, 401, token[:20])
        self.assertEqual(self.http.get("/api/products").status_code, 401)

    def test_unverified_email_refused(self):
        self.assertRaises(self.aws.AuthError, self._claims_with, "false")

    def _claims_with(self, verified):
        from unittest.mock import patch
        claims = {"token_use": "id", "sub": "s", "email": "boss@example.com", "email_verified": verified}
        with patch.object(self.aws.jose_jwt, "decode", return_value=claims), \
                patch.object(self.aws.jose_jwt, "get_unverified_header", return_value={"alg": "RS256"}), \
                patch.object(self.aws, "_signing_key", return_value={}):
            return self.aws.verify_id_token("t")

    def test_roles_and_row_security(self):
        product = {"sku": "T-1", "name": "Test", "mrp": 10}
        self.assertEqual(self.http.post("/api/products", json=product, headers=self.clerk).status_code, 403)
        made = self.http.post("/api/products", json=product, headers=self.boss)
        self.assertEqual(made.status_code, 201, made.text)
        pid = made.json()["id"]
        store = self.http.post("/api/stores", json={"code": "T1", "name": "T1"}, headers=self.boss).json()
        stock = self.http.post("/api/inventory", headers=self.boss, json={
            "product_id": pid, "store_id": store["id"], "current_stock": 5})
        self.assertEqual(stock.status_code, 201, stock.text)
        try:
            self.assertEqual(self.http.get("/api/inventory", headers=self.boss).json()["total"], 1)
            self.assertEqual(self.http.get("/api/inventory", headers=self.clerk).json()["total"], 0)
            for path in ("dashboard", "replenishment", "orders", "transfers", "alerts", "stores",
                         "products", "categories", "settings", "users", "audit-logs", "imports",
                         "site/announcements", "warehouse/stats", "dashboard/sales-trend",
                         "export/inventory", f"forecast?product_id={pid}&store_id={store['id']}"):
                r = self.http.get(f"/api/{path}", headers=self.boss)
                self.assertEqual(r.status_code, 200, f"{path}: {r.text[:200]}")
            image = self.http.post(f"/api/products/{pid}/image", headers=self.boss,
                                   files={"file": ("a.png", b"png", "image/png")})
            self.assertTrue(image.json()["url"].startswith("https://site.test/media/product-images/"))
            keys = [o["Key"] for o in self.s3.list_objects_v2(Bucket="files")["Contents"]]
            self.assertTrue(all(k.startswith("media/product-images/") for k in keys), keys)
        finally:
            for table, column, value in (("inventory_transactions", "product_id", pid),
                                         ("inventory", "product_id", pid), ("products", "id", pid),
                                         ("stores", "id", store["id"])):
                self.db.table(table).delete().eq(column, value).execute()

    def test_imports_stay_private(self):
        self.db.storage.from_("imports").upload("i/f.xlsx", b"data")
        self.assertEqual(self.s3.get_object(Bucket="files", Key="private/imports/i/f.xlsx")["Body"].read(), b"data")
        self.assertEqual(self.db.storage.from_("imports").download("i/f.xlsx"), b"data")
        self.db.storage.from_("imports").remove(["i/f.xlsx"])

    def test_user_admin(self):
        body = {"email": "New@example.com", "full_name": "New", "role_id": 4, "password": PASSWORD}
        self.assertEqual(self.http.post("/api/auth/admin/users", json=body, headers=self.clerk).status_code, 403)
        made = self.http.post("/api/auth/admin/users", json=body, headers=self.boss)
        self.assertEqual(made.status_code, 201, made.text)
        uid = made.json()["id"]
        r = self.http.post(f"/api/users/{uid}/reset-password", json={"password": "Other-Pass-2"}, headers=self.boss)
        self.assertEqual(r.status_code, 200, r.text)
        self.login("new@example.com", "Other-Pass-2")
        r = self.http.delete(f"/api/users/{uid}", headers=self.boss)
        self.assertEqual(r.status_code, 200, r.text)
        gone = self.http.post("/api/auth/sign-in", json={"email": "new@example.com", "password": "Other-Pass-2"})
        self.assertEqual(gone.status_code, 401)

    def test_sign_up_and_recovery(self):
        r = self.http.post("/api/auth/sign-up", json={
            "email": "fresh@example.com", "password": PASSWORD, "full_name": "Fresh"})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(self.http.post("/api/auth/sign-in", json={
            "email": "fresh@example.com", "password": PASSWORD}).status_code, 403)
        r = self.http.post("/api/auth/verify-otp", json={"email": "fresh@example.com", "token": "123456"})
        self.assertEqual((r.status_code, r.json()["access_token"]), (200, None), r.text)
        # Cognito marks the address verified on confirmation; the simulator doesn't.
        self.cognito.admin_update_user_attributes(
            UserPoolId=self.pool, Username="fresh@example.com",
            UserAttributes=[{"Name": "email_verified", "Value": "true"}])
        me = self.http.get("/api/auth/me", headers=self.login("fresh@example.com")).json()
        self.assertEqual(me["role"], "store_manager")
        self.assertEqual(self.http.post("/api/auth/reset-password", json={"new_password": "Third-Pass-3"},
                                        headers=self.boss).status_code, 401)


if __name__ == "__main__":
    unittest.main()
