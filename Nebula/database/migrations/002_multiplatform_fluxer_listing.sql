-- Multi-platform public listing: Discord (existing) + manual Fluxer communities.
-- Run after 001_listing_popup_and_shop.sql
--
-- If CREATE OR REPLACE VIEW fails (e.g. different column names), adjust to match
-- your existing public_listing, or drop dependent objects first.

ALTER TABLE servers ADD COLUMN IF NOT EXISTS listing_platform TEXT NOT NULL DEFAULT 'discord';
ALTER TABLE servers ADD COLUMN IF NOT EXISTS appears_on_listing BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE servers ADD COLUMN IF NOT EXISTS owner_discord_id TEXT;

ALTER TABLE servers DROP CONSTRAINT IF EXISTS servers_listing_platform_check;
ALTER TABLE servers ADD CONSTRAINT servers_listing_platform_check
  CHECK (listing_platform IN ('discord', 'fluxer'));

COMMENT ON COLUMN servers.listing_platform IS 'discord = Discord guild; fluxer = manual Fluxer community listing';
COMMENT ON COLUMN servers.appears_on_listing IS 'For fluxer rows: show on public listing. Discord uses server_setup.listed.';
COMMENT ON COLUMN servers.owner_discord_id IS 'Discord user id of creator (fluxer manual listings)';

UPDATE servers SET listing_platform = 'discord' WHERE listing_platform IS NULL;

-- Recreate public listing view (includes trust fields for website/socials)
CREATE OR REPLACE VIEW public_listing AS
SELECT
  s.server_id,
  s.name,
  s.short_description,
  s.description,
  s.invite_link,
  s.niche,
  s.size_tier,
  COALESCE(b.bump_count, 0)::bigint AS bump_count,
  (p.server_id IS NOT NULL) AS is_premium,
  b.last_bumped,
  s.listing_platform,
  COALESCE(s.twitter_url, '')  AS twitter_url,
  COALESCE(s.instagram_url, '') AS instagram_url,
  COALESCE(s.youtube_url, '') AS youtube_url,
  COALESCE(s.website_url, '') AS website_url
FROM servers s
LEFT JOIN server_setup ss ON ss.server_id = s.server_id
LEFT JOIN bump_servers b ON b.server_id = s.server_id
LEFT JOIN premium p ON p.server_id = s.server_id
WHERE
  (s.listing_platform = 'discord' AND COALESCE(ss.listed, false) = true)
  OR (s.listing_platform = 'fluxer' AND s.appears_on_listing = true);
