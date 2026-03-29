// supabase/functions/manage-ads/index.ts
// Manage ad purchases and active ads listing

import { serve } from "https://deno.land/std@0.168.0/http/server.ts";
import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "Content-Type, Authorization",
  "Access-Control-Allow-Methods": "POST, GET, OPTIONS",
};

const AD_PLANS = {
  featured: { cost: 150, days: 1 },
  priority: { cost: 250, days: 7 },
  banner: { cost: 800, days: 30 },
};

serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
  if (req.method !== "GET" && req.method !== "POST") {
    return new Response(JSON.stringify({ error: "Method not allowed" }), { status: 405, headers: { ...CORS, "Content-Type": "application/json" } });
  }

  const url = new URL(req.url);
  const action = url.searchParams.get("action");
  const discord_id = url.searchParams.get("discord_id");

  if (!action) {
    return new Response(JSON.stringify({ error: "Missing action" }), { status: 400, headers: { ...CORS, "Content-Type": "application/json" } });
  }

  const sb = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);

  try {
    switch (action) {
      case "get":
        return await getAds(sb);
      case "buy":
        if (!discord_id) {
          return new Response(JSON.stringify({ error: "Missing discord_id" }), { status: 400, headers: { ...CORS, "Content-Type": "application/json" } });
        }
        return await buyAds(sb, req, discord_id);
      default:
        return new Response(JSON.stringify({ error: "Unknown action" }), { status: 400, headers: { ...CORS, "Content-Type": "application/json" } });
    }
  } catch (err) {
    console.error("manage-ads error", err);
    return new Response(JSON.stringify({ error: "Server error" }), { status: 500, headers: { ...CORS, "Content-Type": "application/json" } });
  }
});

async function getAds(sb: any) {
  const { data, error } = await sb
    .from("ads")
    .select("*, servers(*)")
    .eq("status", "active")
    .gt("expires_at", new Date().toISOString())
    .order("expires_at", { ascending: true });

  if (error) throw error;
  return new Response(JSON.stringify({ ads: data }), { status: 200, headers: { ...CORS, "Content-Type": "application/json" } });
}

async function buyAds(sb: any, req: Request, discord_id: string) {
  const body = await req.json();
  const { server_id, plan } = body;

  if (!server_id || !plan || !AD_PLANS[plan]) {
    return new Response(JSON.stringify({ error: "Missing server_id or invalid plan" }), { status: 400, headers: { ...CORS, "Content-Type": "application/json" } });
  }

  const planInfo = AD_PLANS[plan];

  const { data: user, error: userErr } = await sb
    .from("users_credits")
    .select("*")
    .eq("discord_id", discord_id)
    .single();

  if (userErr) throw userErr;
  if (!user || user.credits < planInfo.cost) {
    return new Response(JSON.stringify({ error: "Insufficient credits" }), { status: 402, headers: { ...CORS, "Content-Type": "application/json" } });
  }

  const { error: subErr } = await sb.rpc("subtract_credits", {
    p_discord_id: discord_id,
    p_amount: planInfo.cost,
  });

  if (subErr) throw subErr;

  const expiresAt = new Date(Date.now() + planInfo.days * 86400000).toISOString();
  const { data: ad, error: adErr } = await sb
    .from("ads")
    .insert([{ server_id, creator_id: discord_id, plan, status: "active", cost_credits: planInfo.cost, expires_at: expiresAt }])
    .single();

  if (adErr) throw adErr;

  return new Response(JSON.stringify({ success: true, remainingCredits: user.credits - planInfo.cost, ad }), { status: 200, headers: { ...CORS, "Content-Type": "application/json" } });
}
