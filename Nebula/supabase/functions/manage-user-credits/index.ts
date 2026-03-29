// supabase/functions/manage-user-credits/index.ts
// Manage user credits: get balance, add credits, redeem rewards
//
// Deploy: supabase functions deploy manage-user-credits

import { serve } from "https://deno.land/std@0.168.0/http/server.ts";
import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "Content-Type, Authorization",
  "Access-Control-Allow-Methods": "POST, GET, OPTIONS",
};

serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
  if (req.method !== "POST" && req.method !== "GET") {
    return new Response(JSON.stringify({ error: "Method not allowed" }), {
      status: 405,
      headers: { ...CORS, "Content-Type": "application/json" },
    });
  }

  try {
    const url = new URL(req.url);
    const action = url.searchParams.get("action"); // "get", "add", "redeem"
    const discord_id = url.searchParams.get("discord_id");

    if (!discord_id) {
      return new Response(JSON.stringify({ error: "Missing discord_id" }), {
        status: 400,
        headers: { ...CORS, "Content-Type": "application/json" },
      });
    }

    const sb = createClient(
      Deno.env.get("SUPABASE_URL")!,
      Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!
    );

    switch (action) {
      case "get":
        return await handleGet(sb, discord_id);
      case "add":
        return await handleAdd(sb, discord_id, req);
      case "redeem":
        return await handleRedeem(sb, discord_id, req);
      case "shop":
        if (req.method !== "POST") {
          return new Response(JSON.stringify({ error: "Use POST for shop" }), {
            status: 405,
            headers: { ...CORS, "Content-Type": "application/json" },
          });
        }
        return await handleShop(sb, discord_id, req);
      default:
        return new Response(JSON.stringify({ error: "Invalid action" }), {
          status: 400,
          headers: { ...CORS, "Content-Type": "application/json" },
        });
    }
  } catch (err) {
    console.error("manage-user-credits error:", err);
    return new Response(JSON.stringify({ error: "Server error" }), {
      status: 500,
      headers: { ...CORS, "Content-Type": "application/json" },
    });
  }
});

async function handleGet(sb: any, discord_id: string) {
  const { data: user, error } = await sb
    .from("users_credits")
    .select("*")
    .eq("discord_id", discord_id)
    .single();

  if (error && error.code !== "PGRST116") {
    throw error;
  }

  if (!user) {
    return new Response(
      JSON.stringify({
        credits: 0,
        total_earned: 0,
        username: "User",
      }),
      {
        status: 200,
        headers: { "Content-Type": "application/json", ...CORS },
      }
    );
  }

  return new Response(JSON.stringify(user), {
    status: 200,
    headers: { "Content-Type": "application/json", ...CORS },
  });
}

async function handleAdd(sb: any, discord_id: string, req: Request) {
  const { amount, source } = await req.json();
  if (!amount || amount <= 0) {
    return new Response(JSON.stringify({ error: "Invalid amount" }), {
      status: 400,
      headers: { "Content-Type": "application/json", ...CORS },
    });
  }

  // Ensure user exists
  const { data: existing } = await sb
    .from("users_credits")
    .select("id")
    .eq("discord_id", discord_id)
    .single();

  if (!existing) {
    await sb
      .from("users_credits")
      .insert({
        discord_id,
        username: `User-${discord_id}`,
        credits: amount,
        total_earned: amount,
      });
  } else {
    await sb.rpc("add_credits", {
      p_discord_id: discord_id,
      p_amount: amount,
    });
  }

  const { data: updated } = await sb
    .from("users_credits")
    .select("*")
    .eq("discord_id", discord_id)
    .single();

  return new Response(JSON.stringify(updated), {
    status: 200,
    headers: { "Content-Type": "application/json", ...CORS },
  });
}

async function handleRedeem(sb: any, discord_id: string, req: Request) {
  const { reward_id } = await req.json();

  const { data: reward } = await sb
    .from("reward_tiers")
    .select("*")
    .eq("id", reward_id)
    .single();

  if (!reward) {
    return new Response(JSON.stringify({ error: "Reward not found" }), {
      status: 404,
      headers: { "Content-Type": "application/json", ...CORS },
    });
  }

  const { data: user } = await sb
    .from("users_credits")
    .select("*")
    .eq("discord_id", discord_id)
    .single();

  if (!user || user.credits < reward.cost_credits) {
    return new Response(
      JSON.stringify({ error: "Insufficient credits" }),
      {
        status: 402,
        headers: { "Content-Type": "application/json", ...CORS },
      }
    );
  }

  // Deduct and record redemption
  await sb.rpc("subtract_credits", {
    p_discord_id: discord_id,
    p_amount: reward.cost_credits,
  });

  const expiresAt = reward.duration_days
    ? new Date(Date.now() + reward.duration_days * 86400000).toISOString()
    : null;

  await sb.from("user_rewards_redeemed").insert({
    discord_id,
    reward_type: reward.reward_type,
    reward_name: reward.reward_name,
    cost_credits: reward.cost_credits,
    expires_at: expiresAt,
  });

  return new Response(JSON.stringify({ success: true, reward: reward.reward_name }), {
    status: 200,
    headers: { "Content-Type": "application/json", ...CORS },
  });
}

/** Credit shop: premium_30d (500 credits), popup_views_100 (100 credits → +100 impressions goal) */
const SHOP_ITEMS: Record<string, { cost: number; views?: number }> = {
  premium_30d: { cost: 500 },
  popup_views_100: { cost: 100, views: 100 },
};

async function handleShop(sb: any, discord_id: string, req: Request) {
  const body = await req.json();
  const { item, server_id } = body as { item?: string; server_id?: string };
  const def = item ? SHOP_ITEMS[item] : undefined;
  if (!def || !server_id) {
    return new Response(
      JSON.stringify({ error: "Invalid item or missing server_id" }),
      { status: 400, headers: { ...CORS, "Content-Type": "application/json" } },
    );
  }

  const { data: user, error: userErr } = await sb
    .from("users_credits")
    .select("*")
    .eq("discord_id", discord_id)
    .single();

  if (userErr && userErr.code !== "PGRST116") throw userErr;
  if (!user || user.credits < def.cost) {
    return new Response(JSON.stringify({ error: "Insufficient credits" }), {
      status: 402,
      headers: { ...CORS, "Content-Type": "application/json" },
    });
  }

  const { error: subErr } = await sb.rpc("subtract_credits", {
    p_discord_id: discord_id,
    p_amount: def.cost,
  });
  if (subErr) throw subErr;

  try {
    if (item === "premium_30d") {
      const expiry = new Date(Date.now() + 30 * 86400000).toISOString();
      const { error: pErr } = await sb.from("premium").upsert(
        {
          server_id,
          granted: new Date().toISOString(),
          expiry,
        },
        { onConflict: "server_id" },
      );
      if (pErr) throw pErr;
      return new Response(JSON.stringify({ success: true, item, expiry }), {
        status: 200,
        headers: { ...CORS, "Content-Type": "application/json" },
      });
    }

    if (item === "popup_views_100") {
      const v = def.views ?? 100;
      const { data: srv, error: sErr } = await sb
        .from("servers")
        .select("listing_popup_impressions_goal, listing_popup_impressions_delivered, listing_popup_ad")
        .eq("server_id", server_id)
        .maybeSingle();
      if (sErr) throw sErr;
      const curGoal = srv?.listing_popup_impressions_goal ?? 0;
      const delivered = srv?.listing_popup_impressions_delivered ?? 0;
      const nextGoal = curGoal + v;
      const hasAd = !!srv?.listing_popup_ad;
      const { error: uErr } = await sb
        .from("servers")
        .update({
          listing_popup_impressions_goal: nextGoal,
          listing_popup_active: hasAd && delivered < nextGoal,
        })
        .eq("server_id", server_id);
      if (uErr) throw uErr;
      return new Response(
        JSON.stringify({
          success: true,
          item,
          listing_popup_impressions_goal: nextGoal,
        }),
        { status: 200, headers: { ...CORS, "Content-Type": "application/json" } },
      );
    }

    await sb.rpc("add_credits", { p_discord_id: discord_id, p_amount: def.cost });
    return new Response(JSON.stringify({ error: "Unknown shop item" }), {
      status: 400,
      headers: { ...CORS, "Content-Type": "application/json" },
    });
  } catch (e) {
    await sb.rpc("add_credits", { p_discord_id: discord_id, p_amount: def.cost });
    throw e;
  }
}
