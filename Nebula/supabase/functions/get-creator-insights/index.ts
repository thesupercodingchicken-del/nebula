// supabase/functions/get-creator-insights/index.ts
// Get analytics insights for creators: correlations, recommendations, performance
//
// Deploy: supabase functions deploy get-creator-insights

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
    const server_id = url.searchParams.get("server_id");

    if (!server_id) {
      return new Response(JSON.stringify({ error: "Missing server_id" }), {
        status: 400,
        headers: { ...CORS, "Content-Type": "application/json" },
      });
    }

    const sb = createClient(
      Deno.env.get("SUPABASE_URL")!,
      Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!
    );

    // Get last 7 days stats
    const sevenDaysAgo = new Date();
    sevenDaysAgo.setDate(sevenDaysAgo.getDate() - 7);

    const { data: stats } = await sb
      .from("stats")
      .select("*")
      .eq("server_id", server_id)
      .gte("stat_date", sevenDaysAgo.toISOString().split("T")[0])
      .order("stat_date", { ascending: false });

    // Get analytics events
    const { data: events } = await sb
      .from("analytics_events")
      .select("*")
      .eq("server_id", server_id)
      .gte("recorded_at", sevenDaysAgo.toISOString())
      .order("recorded_at", { ascending: false });

    // Calculate correlation: joins vs content drops
    let correlationScore = 0;
    const contentDrops = events?.filter((e) => e.event_type === "content_drop") || [];
    const totalJoins = stats?.reduce((sum, s) => sum + (s.joins || 0), 0) || 0;

    if (contentDrops.length > 0 && totalJoins > 0) {
      // Simple correlation: higher joins per drop = better correlation
      correlationScore = Math.round((totalJoins / contentDrops.length) * 10);
    }

    // Get creator feature config
    const { data: creatorFeatures } = await sb
      .from("creator_features")
      .select("*")
      .eq("server_id", server_id)
      .single();

    const insights = {
      period: "7 days",
      total_joins: totalJoins,
      average_joins_per_day: Math.round(totalJoins / 7),
      content_drops: contentDrops.length,
      correlation_score: correlationScore,
      youtube_connected: !!creatorFeatures?.youtube_channel_id,
      recommendations: generateRecommendations(
        totalJoins,
        contentDrops.length,
        correlationScore
      ),
    };

    return new Response(JSON.stringify(insights), {
      status: 200,
      headers: { ...CORS, "Content-Type": "application/json" },
    });
  } catch (err) {
    console.error("get-creator-insights error:", err);
    return new Response(JSON.stringify({ error: "Server error" }), {
      status: 500,
      headers: { ...CORS, "Content-Type": "application/json" },
    });
  }
});

function generateRecommendations(
  joins: number,
  contentDrops: number,
  correlationScore: number
): string[] {
  const recs: string[] = [];

  if (contentDrops === 0) {
    recs.push("Connect your YouTube channel to enable content drop alerts!");
  }

  if (correlationScore > 50) {
    recs.push("Your content is driving significant server growth! Keep it up!");
  } else if (correlationScore < 10 && joins < 10) {
    recs.push("Consider promoting your server in your content descriptions.");
  }

  if (joins < 5 && joins > 0) {
    recs.push("Growth is steady! Consistency matters—post regularly.");
  }

  if (recs.length === 0) {
    recs.push("Your server is growing! Monitor correlations between posts and joins.");
  }

  return recs;
}
