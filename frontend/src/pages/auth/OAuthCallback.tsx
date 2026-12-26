import { useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Check, Loader2 } from "lucide-react";
import { completeGoogleSignIn } from "@/lib/google";
import { useAuth } from "@/context/AuthContext";
import { ErrorNote } from "@/components/ui/primitives";
import { AuthShell } from "./AuthShell";

/** Google returns here through Cognito. The backend then resolves the profile. */
export default function OAuthCallback() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const { adoptSession } = useAuth();
  const [error, setError] = useState<Error | null>(null);
  const [done, setDone] = useState(false);
  const ran = useRef(false);

  useEffect(() => {
    if (ran.current) return;      // StrictMode double-invoke guard
    ran.current = true;

    (async () => {
      try {
        await adoptSession(await completeGoogleSignIn(params));
        setDone(true);
        setTimeout(() => navigate("/app", { replace: true }), 500);
      } catch (cause) {
        setError(cause instanceof Error ? cause : new Error("Sign-in could not be completed."));
      }
    })();
  }, [adoptSession, navigate, params]);

  return (
    <AuthShell
      title={done ? "Signed in" : "Finishing sign-in"}
      subtitle={done ? "Opening your workspace…" : "Confirming your Google account."}
      footer={
        error && (
          <button className="text-wine hover:underline" onClick={() => navigate("/sign-in")}>
            Back to sign in
          </button>
        )
      }
    >
      {error ? (
        <ErrorNote error={error} />
      ) : (
        <div className="flex items-center gap-3 rounded-xl border border-line bg-white/60 px-4 py-3.5 text-sm">
          {done
            ? <Check className="h-4.5 w-4.5 text-healthy" />
            : <Loader2 className="h-4.5 w-4.5 animate-spin text-wine" />}
          <span className="text-ink-muted">
            {done ? "Profile and permissions loaded." : "Verifying your account…"}
          </span>
        </div>
      )}
    </AuthShell>
  );
}
