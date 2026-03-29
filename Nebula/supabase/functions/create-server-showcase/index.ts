// supabase/functions/create-server-showcase/index.ts
// Generate unique slugs and create server showcase entries
//
// Deploy: supabase functions deploy create-server-showcase

import { serve } from "https://deno.land/std@0.168.0/http/server.ts";
import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "Content-Type, Authorization",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};

serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
  if (req.method !== "POST") {
    return new Response(JSON.stringify({ error: "Method not allowed" }), {
      status: 405,
      headers: { ...CORS, "Content-Type": "application/json" },
    });
  }

  try {
    const { server_id, server_name, short_description, description } = await req.json();
    if (!server_id || !server_name) {
      return new Response(JSON.stringify({ error: "Missing required fields" }), {
        status: 400,
        headers: { ...CORS, "Content-Type": "application/json" },
      });
    }

    const sb = createClient(
      Deno.env.get("SUPABASE_URL")!,
      Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!
    );

    // Generate unique slug from server name
    let slug = server_name
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "");

    // Ensure slug is unique by checking existing
    let baseSlug = slug;
    let counter = 1;
    while (true) {
      const { data: existing } = await sb
        .from("server_showcase")
        .select("id")
        .eq("slug", slug)
        .single();

      if (!existing) break;
      slug = `${baseSlug}-${counter}`;
      counter++;
    }

    // Create showcase entry
    const { data: showcase, error } = await sb
      .from("server_showcase")
      .insert({
        server_id,
        slug,
        seo_title: `${server_name} — Nebula Network`,
        seo_description: short_description || description || "Join us on the Nebula Discord network!",
      })
      .select()
      .single();

    if (error) {
      console.error("Create showcase error:", error);
      return new Response(JSON.stringify({ error: "Failed to create showcase" }), {
        status: 500,
        headers: { ...CORS, "Content-Type": "application/json" },
      });
    }

    return new Response(
      JSON.stringify({
        slug: showcase.slug,
        share_url: `https://serverbuilders.gg/server?slug=${showcase.slug}`,
      }),
      {
        status: 200,
        headers: { ...CORS, "Content-Type": "application/json" },
      }
    );
  } catch (err) {
    console.error("create-server-showcase error:", err);
    return new Response(JSON.stringify({ error: "Server error" }), {
      status: 500,
      headers: { ...CORS, "Content-Type": "application/json" },
    });
  }
});
