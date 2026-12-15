import { Logo } from "@/components/Logo";

import { DevSignIn } from "./DevSignIn";

// US-02 (RT-151): the real email/password form, forgot-password and reset pages go here.
export function LoginPage() {
  return (
    <main className="grid min-h-screen place-items-center bg-canvas px-4 py-10">
      <section
        aria-labelledby="page-title"
        className="w-full max-w-sm rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        <div className="flex justify-center">
          <Logo tagline />
        </div>
        <h1 id="page-title" className="mt-6 text-center text-2xl font-semibold">
          Welcome back
        </h1>
        <p className="mt-1 text-center text-slate-600">Sign in to your account</p>
        <p className="mt-6 rounded-lg bg-slate-50 p-3 text-center text-sm text-slate-600">
          Email sign-in is coming soon (US-02).
        </p>
        {import.meta.env.DEV && <DevSignIn />}
      </section>
    </main>
  );
}
