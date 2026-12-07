import { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { AlertCircle, Eye, EyeOff, Lock, Mail } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { AuthInitSkeleton } from "../components/skeletons/Authinitskeleton";
import corobLogo from "../assets/corob-logo.png";
import loginImage from "../assets/corob.png";

const field =
    "h-12 w-full rounded-full border border-gray-300 bg-surface pl-11 pr-5 text-sm text-ink outline-none transition-colors placeholder:text-gray-400 hover:border-gray-400 focus-visible:border-forest focus-visible:ring-2 focus-visible:ring-lime/60";

export default function Login() {
    const { initialized, authenticated, roles, signIn } = useAuth();
    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");
    const [showPassword, setShowPassword] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [submitting, setSubmitting] = useState(false);

    useEffect(() => {
        document.title = "Sign in — Corob Service";
    }, []);

    if (!initialized) {
        return <AuthInitSkeleton />;
    }

    if (authenticated) {
        if (roles.includes("admin") || roles.includes("corob_employee")) return <Navigate to="/dashboard/focus" replace />;
        if (roles.includes("customer")) return <Navigate to="/customer/pm" replace />;
        return <Navigate to="/unauthorized" replace />;
    }

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        setSubmitting(true);
        setError(null);
        const errMsg = await signIn(email, password);
        setSubmitting(false);
        if (errMsg) setError(errMsg);
    };

    return (
        <div className="flex min-h-screen items-center justify-center bg-bg p-4 sm:p-8">
            <div className="grid w-full max-w-6xl overflow-hidden rounded-[2rem] bg-surface shadow-[0_20px_60px_rgba(20,40,30,0.14)] lg:min-h-[640px] lg:grid-cols-[1fr_1.5fr]">
                {/* Form side */}
                <div className="flex flex-col px-8 py-10 sm:px-14">
                    <img src={corobLogo} alt="Corob" className="h-9 w-auto self-start" />

                    <form onSubmit={handleSubmit} className="my-auto w-full max-w-sm py-10">
                        <h1 className="mb-8 text-3xl font-semibold text-ink">Welcome back</h1>

                        {error && (
                            <div
                                role="alert"
                                className="mb-5 flex items-start gap-2 rounded-2xl border border-red/20 bg-red-soft p-3 text-sm text-red"
                            >
                                <AlertCircle size={16} className="mt-0.5 shrink-0" aria-hidden />
                                <span>{error}</span>
                            </div>
                        )}

                        <label htmlFor="email" className="mb-1.5 ml-4 block text-xs font-medium text-muted">
                            Work email
                        </label>
                        <div className="relative mb-5">
                            <Mail size={16} aria-hidden className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-gray-400" />
                            <input
                                id="email"
                                type="email"
                                required
                                autoComplete="username"
                                value={email}
                                onChange={(e) => setEmail(e.target.value)}
                                placeholder="you@email.com"
                                className={field}
                            />
                        </div>

                        <label htmlFor="password" className="mb-1.5 ml-4 block text-xs font-medium text-muted">
                            Password
                        </label>
                        <div className="relative mb-8">
                            <Lock size={16} aria-hidden className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-gray-400" />
                            <input
                                id="password"
                                type={showPassword ? "text" : "password"}
                                required
                                autoComplete="current-password"
                                value={password}
                                onChange={(e) => setPassword(e.target.value)}
                                placeholder="Enter your password"
                                className={`${field} pr-12`}
                            />
                            <button
                                type="button"
                                onClick={() => setShowPassword((s) => !s)}
                                aria-label={showPassword ? "Hide password" : "Show password"}
                                className="absolute right-3 top-1/2 -translate-y-1/2 rounded-full p-1.5 text-gray-400 transition-colors hover:text-muted"
                            >
                                {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                            </button>
                        </div>

                        <button
                            type="submit"
                            disabled={submitting}
                            className="h-12 w-full rounded-full bg-forest text-sm font-medium text-white shadow-[0_8px_20px_rgba(22,74,56,0.25)] transition-all hover:bg-forest-deep focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-lime disabled:opacity-60"
                        >
                            {submitting ? "Signing in…" : "Sign in"}
                        </button>
                    </form>
                </div>

                <aside className="relative hidden border-l border-border bg-[#F4F5F5] lg:block">
                    <img
                        src={loginImage}
                        alt=""
                        className="absolute inset-0 h-full w-full object-cover object-[16%_center]"
                    />
                </aside>
            </div>
        </div>
    );
}
