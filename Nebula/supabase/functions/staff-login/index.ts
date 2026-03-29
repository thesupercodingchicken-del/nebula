// supabase/functions/staff-login/index.ts
// Secure staff login — bcrypt on server, hash never exposed to browser
//
// Deploy: supabase functions deploy staff-login
// Set secrets:
//   supabase secrets set JWT_SECRET=<random 64-char string>

import { serve } from "https://deno.land/std@0.168.0/http/server.ts";
import { createClient } from "https://esm.sh/@supabase/supabase-js@2";
import * as bcrypt from "https://deno.land/x/bcrypt@v0.4.1/mod.ts";
import { create } from "https://deno.land/x/djwt@v2.8/mod.ts";

const CORS = {
  "Access-Control-Allow-Origin":  "*",
  "Access-Control-Allow-Headers": "Content-Type, Authorization",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};

async function getJwtKey(): Promise<CryptoKey> {
  const secret = Deno.env.get("JWT_SECRET");
  if (!secret) throw new Error("JWT_SECRET not set");
  const enc = new TextEncoder().encode(secret);
  return crypto.subtle.importKey("raw", enc, { name: "HMAC", hash: "SHA-256" }, false, ["sign", "verify"]);
}

serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
  if (req.method !== "POST") {
    return new Response(JSON.stringify({ error: "Method not allowed" }), {
      status: 405, headers: { ...CORS, "Content-Type": "application/json" }
    });
  }

  try {
    const { discord_id, discord_token, password } = await req.json();
    if (!discord_id || !discord_token || !password) {
      return new Response(JSON.stringify({ error: "Missing fields" }), {
        status: 400, headers: { ...CORS, "Content-Type": "application/json" }
      });
    }

    // 1. Verify discord_token actually belongs to discord_id (prevents forging)
    const discordRes = await fetch("https://discord.com/api/users/@me", {
      headers: { Authorization: `Bearer ${discord_token}` }
    });
    if (!discordRes.ok) {
      return new Response(JSON.stringify({ error: "Invalid Discord token" }), {
        status: 401, headers: { ...CORS, "Content-Type": "application/json" }
      });
    }
    const discordUser = await discordRes.json();
    if (discordUser.id !== discord_id) {
      return new Response(JSON.stringify({ error: "Discord ID mismatch" }), {
        status: 401, headers: { ...CORS, "Content-Type": "application/json" }
      });
    }

    // 2. Look up account using SERVICE_ROLE key — RLS blocks anon access
    const sb = createClient(
      Deno.env.get("SUPABASE_URL")!,
      Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!
    );
    const { data: acc, error } = await sb
      .from("staff_accounts")
      .select("discord_id, username, pass_hash")
      .eq("discord_id", discord_id)
      .single();

    if (error || !acc) {
      // Constant-time dummy compare so timing can't reveal valid IDs
      await bcrypt.compare("dummy", "$2b$10$abcdefghijklmnopqrstuuABC123456789012345678901234567890");
      return new Response(JSON.stringify({ error: "Invalid credentials" }), {
        status: 401, headers: { ...CORS, "Content-Type": "application/json" }
      });
    }

    // 3. bcrypt compare server-side — hash never sent to browser
    const valid = await bcrypt.compare(password, acc.pass_hash);
    if (!valid) {
      return new Response(JSON.stringify({ error: "Invalid credentials" }), {
        status: 401, headers: { ...CORS, "Content-Type": "application/json" }
      });
    }

    // 4. Issue signed JWT — 8 hour session
    const key = await getJwtKey();
    const now = Math.floor(Date.now() / 1000);
    const token = await create(
      { alg: "HS256", typ: "JWT" },
      { sub: acc.discord_id, username: acc.username, avatar: discordUser.avatar, iat: now, exp: now + 28800 },
      key
    );

    return new Response(JSON.stringify({ token, username: acc.username }), {
      status: 200, headers: { ...CORS, "Content-Type": "application/json" }
    });

  } catch (err) {
    console.error("staff-login error:", err);
    return new Response(JSON.stringify({ error: "Server error" }), {
      status: 500, headers: { ...CORS, "Content-Type": "application/json" }
    });
  }
});