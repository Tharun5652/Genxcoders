/**
 * Google sign-in through Amazon Cognito (authorization code flow with PKCE).
 *
 * Email and password sign-in goes through the backend instead. Google has to
 * start in the browser because it is a full-page redirect.
 */
const domain = (import.meta.env.VITE_COGNITO_DOMAIN ?? "").replace(/\/+$/, "");
const clientId = import.meta.env.VITE_COGNITO_CLIENT_ID ?? "";

/** Set VITE_GOOGLE_ENABLED=true once Google is added to the Cognito user pool. */
export const googleConfigured =
  Boolean(domain && clientId) && import.meta.env.VITE_GOOGLE_ENABLED === "true";

const VERIFIER = "rm.pkce_verifier";
const STATE = "rm.oauth_state";
const redirectUri = () => `${window.location.origin}/auth/callback`;

const base64url = (bytes: Uint8Array) =>
  btoa(String.fromCharCode(...bytes))
    .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const random = () => base64url(crypto.getRandomValues(new Uint8Array(32)));

export async function signInWithGoogle(): Promise<void> {
  if (!googleConfigured) throw new Error("Google sign-in isn't set up yet.");
  const verifier = random();
  const state = random();
  sessionStorage.setItem(VERIFIER, verifier);
  sessionStorage.setItem(STATE, state);
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier));
  window.location.assign(`${domain}/oauth2/authorize?${new URLSearchParams({
    identity_provider: "Google", response_type: "code", client_id: clientId,
    redirect_uri: redirectUri(), scope: "openid email profile", state,
    code_challenge_method: "S256", code_challenge: base64url(new Uint8Array(digest)),
  })}`);
}

/** Exchanges the code in the callback URL for a Cognito ID token. */
export async function completeGoogleSignIn(params: URLSearchParams): Promise<string> {
  const verifier = sessionStorage.getItem(VERIFIER);
  const state = sessionStorage.getItem(STATE);
  sessionStorage.removeItem(VERIFIER);
  sessionStorage.removeItem(STATE);

  const code = params.get("code");
  if (!code || !verifier || !state || params.get("state") !== state) {
    throw new Error("Google sign-in wasn't completed. Try again.");
  }
  const response = await fetch(`${domain}/oauth2/token`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "authorization_code", client_id: clientId, code,
      redirect_uri: redirectUri(), code_verifier: verifier,
    }),
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok || !result.id_token) {
    throw new Error("Google sign-in couldn't be completed. Try again.");
  }
  return result.id_token;
}
