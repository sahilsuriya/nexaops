"use client";
import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button, Field, inputCls, useToast } from "@/components/ui";
import { ApiError, post, tokens } from "@/lib/api";
import { WS_HUE, WS_LABEL } from "@/lib/format";

const email = z.string().trim().toLowerCase().email("Enter a valid email address");
const pw = z.string().min(10, "Use at least 10 characters").regex(/[A-Za-z]/, "Include a letter").regex(/\d/, "Include a digit");
const loginSchema = z.object({ email, password: z.string().min(1, "Enter your password") });
const registerSchema = z.object({ full_name: z.string().min(1, "Enter your name"), organisation: z.string().min(2, "Enter your organisation"), email, password: pw });
const forgotSchema = z.object({ email });
const resetSchema = z.object({ token: z.string().min(10, "Paste the reset code"), password: pw });

export default function LoginPage() {
  const [mode, setMode] = useState<"login" | "register" | "forgot" | "reset">("login");
  const [ws, setWs] = useState<string[]>(Object.keys(WS_LABEL));
  const [serverError, setServerError] = useState("");
  const [devToken, setDevToken] = useState("");
  const router = useRouter();
  const toast = useToast();
  const schema = { login: loginSchema, register: registerSchema, forgot: forgotSchema, reset: resetSchema }[mode];
  const { register, handleSubmit, reset, formState: { errors, isSubmitting } } = useForm<any>({ resolver: zodResolver(schema as any) });
  const go = (m: typeof mode) => { setMode(m); setServerError(""); reset(); };

  const onSubmit = async (v: any) => {
    setServerError("");
    try {
      if (mode === "login") { tokens.save((await post("/auth/login", v)).data); router.replace("/overview"); }
      else if (mode === "register") { tokens.save((await post("/auth/register", { ...v, workspaces: ws })).data); router.replace("/overview"); }
      else if (mode === "forgot") { const r = await post("/auth/forgot-password", v); setDevToken(r.data.dev_reset_token || ""); toast(r.data.message); if (r.data.dev_reset_token) go("reset"); }
      else { await post("/auth/reset-password", v); toast("Password updated. Sign in with your new password."); go("login"); }
    } catch (e) {
      const err = e as ApiError;
      setServerError(err.fields?.length ? err.fields.map((f) => f.message).join(". ") : err.message);
    }
  };
  const fill = () => { (document.getElementById("email") as HTMLInputElement).value = "demo@nexaops.local"; (document.getElementById("password") as HTMLInputElement).value = "DemoPass123!"; };

  return (
    <div className="grid min-h-screen lg:grid-cols-[1.05fr_1fr]">
      <div className="hidden flex-col justify-between bg-ink-900 p-12 text-white lg:flex">
        <div className="text-xl font-semibold tracking-tight">NexaOps AI</div>
        <div>
          <h1 className="max-w-md text-4xl font-semibold leading-tight tracking-tight">One workspace per kind of work. Every AI draft waits for a person.</h1>
          <ul className="mt-8 grid max-w-md grid-cols-2 gap-x-6 gap-y-2 text-sm text-ink-300">
            {Object.entries(WS_LABEL).map(([k, v]) => <li key={k} className="flex items-center gap-2"><span className="h-2 w-2 rounded-full" style={{ background: WS_HUE[k] }} />{v}</li>)}
          </ul>
        </div>
        <p className="max-w-md text-xs text-ink-300">AI output is a draft for review. It is not professional, legal, medical or engineering advice.</p>
      </div>
      <div className="flex items-center justify-center p-6">
        <form onSubmit={handleSubmit(onSubmit)} className="w-full max-w-sm space-y-4" noValidate>
          <h2 className="text-2xl font-semibold tracking-tight">{{ login: "Sign in", register: "Create your organisation", forgot: "Reset your password", reset: "Choose a new password" }[mode]}</h2>
          {mode === "register" && <><Field label="Your name" error={errors.full_name?.message as string}><input className={inputCls} autoComplete="name" {...register("full_name")} /></Field>
            <Field label="Organisation" error={errors.organisation?.message as string}><input className={inputCls} autoComplete="organization" {...register("organisation")} /></Field></>}
          {mode !== "reset" && <Field label="Email" error={errors.email?.message as string}><input id="email" type="email" className={inputCls} autoComplete="email" {...register("email")} /></Field>}
          {mode === "reset" && <Field label="Reset code" hint={devToken ? "Development mode: the code was filled in for you." : "Enter the code from your email."} error={errors.token?.message as string}><input className={inputCls} defaultValue={devToken} {...register("token")} /></Field>}
          {mode !== "forgot" && <Field label={mode === "reset" ? "New password" : "Password"} hint={mode !== "login" ? "At least 10 characters with letters and digits." : undefined} error={errors.password?.message as string}><input id="password" type="password" className={inputCls} autoComplete={mode === "login" ? "current-password" : "new-password"} {...register("password")} /></Field>}
          {mode === "register" && (
            <fieldset><legend className="mb-1 text-sm font-medium">Workspaces to enable</legend>
              <div className="grid grid-cols-2 gap-1.5">{Object.entries(WS_LABEL).map(([k, v]) => <label key={k} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={ws.includes(k)} onChange={() => setWs(ws.includes(k) ? ws.filter((x) => x !== k) : [...ws, k])} />{v}</label>)}</div>
            </fieldset>)}
          {serverError && <p role="alert" className="rounded-md bg-rose-50 px-3 py-2 text-sm text-rose-800">{serverError}</p>}
          <Button type="submit" loading={isSubmitting} className="w-full">{{ login: "Sign in", register: "Create organisation", forgot: "Send reset link", reset: "Update password" }[mode]}</Button>
          <div className="flex flex-wrap justify-between gap-2 text-sm text-accent-dark">
            {mode === "login" ? <><button type="button" onClick={() => go("register")} className="underline">Create an organisation</button><button type="button" onClick={() => go("forgot")} className="underline">Forgot password?</button></> : <button type="button" onClick={() => go("login")} className="underline">Back to sign in</button>}
          </div>
          {mode === "login" && <button type="button" onClick={fill} className="w-full rounded-md border border-dashed border-paper-line px-3 py-2 text-xs text-text-muted hover:bg-white">Development: fill demo credentials</button>}
        </form>
      </div>
    </div>
  );
}
