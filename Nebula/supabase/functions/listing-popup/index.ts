// Public listing site: list active popup campaigns + record impressions (service role).
// Deploy: supabase functions deploy listing-popup

import { serve } from "https://deno.land/std@0.168.0/http/server.ts";
import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "Content-Type, Authorization",
  "Access-Control-Allow-Methods": "POST, GET, OPTIONS",
};

serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: CORS });

  const sb = createClient(
    Deno.env.get("SUPABASE_URL")!,
    Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!,
  );

  try {
    if (req.method === "GET") {
      const { data: rows, error } = await sb
        .from("servers")
        .select(
          "server_id, name, icon_url, listing_popup_ad, listing_popup_impressions_goal, listing_popup_impressions_delivered, listing_popup_active",
        )
        .eq("listing_popup_active", true)
        .not("listing_popup_ad", "is", null);

      if (error) throw error;

      const campaigns = (rows || []).filter((r: Record<string, unknown>) => {
        const goal = Number(r.listing_popup_impressions_goal || 0);
        const del = Number(r.listing_popup_impressions_delivered || 0);
        return goal > 0 && del < goal;
      }).map((r: Record<string, unknown>) => ({
        server_id: r.server_id,
        name: r.name,
        icon_url: r.icon_url,
        ad: r.listing_popup_ad,
      }));

      return new Response(JSON.stringify({ campaigns }), {
        status: 200,
        headers: { ...CORS, "Content-Type": "application/json" },
      });
    }

    if (req.method === "POST") {
      const body = await req.json();
      const server_id = body?.server_id as string | undefined;
      if (!server_id) {
        return new Response(JSON.stringify({ error: "Missing server_id" }), {
          status: 400,
          headers: { ...CORS, "Content-Type": "application/json" },
        });
      }

      const { data, error } = await sb.rpc("increment_listing_popup_impression", {
        p_server_id: server_id,
      });

      if (error) {
        return new Response(JSON.stringify({ error: error.message }), {
          status: 500,
          headers: { ...CORS, "Content-Type": "application/json" },
        });
      }

      return new Response(JSON.stringify(data), {
        status: 200,
        headers: { ...CORS, "Content-Type": "application/json" },
      });
    }

    return new Response(JSON.stringify({ error: "Method not allowed" }), {
      status: 405,
      headers: { ...CORS, "Content-Type": "application/json" },
    });
  } catch (err) {
    console.error("listing-popup error:", err);
    return new Response(JSON.stringify({ error: "Server error" }), {
      status: 500,
      headers: { ...CORS, "Content-Type": "application/json" },
    });
  }
});
