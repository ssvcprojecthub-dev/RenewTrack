import { DevSignIn } from "./DevSignIn";

// US-02
export function LoginPage() {
  return (
    <section aria-labelledby="page-title" className="p-6">
      <h1 id="page-title" className="text-2xl font-semibold">
        Log in
      </h1>
      <p className="mt-2 text-gray-600">TODO: implement (US-02).</p>
      {import.meta.env.DEV && <DevSignIn />}
    </section>
  );
}
