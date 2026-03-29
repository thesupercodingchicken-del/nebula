-- Run in Supabase SQL editor (or via migration pipeline).
-- Listing popup campaigns + atomic impression counter.

ALTER TABLE servers ADD COLUMN IF NOT EXISTS listing_popup_ad JSONB;
ALTER TABLE servers ADD COLUMN IF NOT EXISTS listing_popup_impressions_goal INT NOT NULL DEFAULT 0;
ALTER TABLE servers ADD COLUMN IF NOT EXISTS listing_popup_impressions_delivered INT NOT NULL DEFAULT 0;
ALTER TABLE servers ADD COLUMN IF NOT EXISTS listing_popup_active BOOLEAN NOT NULL DEFAULT false;

COMMENT ON COLUMN servers.listing_popup_ad IS 'JSON: title, subtitle, buttonText, link, color, bannerUrl (optional)';
COMMENT ON COLUMN servers.listing_popup_impressions_goal IS 'Total contracted impressions (e.g. from credit shop bundles)';
COMMENT ON COLUMN servers.listing_popup_impressions_delivered IS 'How many times the listing popup was shown';
COMMENT ON COLUMN servers.listing_popup_active IS 'Whether the campaign is eligible for rotation on the listing site';

CREATE OR REPLACE FUNCTION public.increment_listing_popup_impression(p_server_id TEXT)
RETURNS JSON
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  g INT;
  d INT;
  a BOOLEAN;
  pad JSONB;
BEGIN
  SELECT listing_popup_impressions_goal, listing_popup_impressions_delivered, listing_popup_active, listing_popup_ad
  INTO g, d, a, pad
  FROM servers WHERE server_id = p_server_id
  FOR UPDATE;

  IF NOT FOUND THEN
    RETURN json_build_object('ok', false, 'error', 'not_found');
  END IF;

  IF NOT a OR g IS NULL OR g <= 0 OR pad IS NULL THEN
    RETURN json_build_object('ok', false, 'error', 'not_eligible', 'delivered', COALESCE(d,0), 'goal', COALESCE(g,0));
  END IF;

  IF d >= g THEN
    UPDATE servers SET listing_popup_active = false WHERE server_id = p_server_id;
    RETURN json_build_object('ok', false, 'error', 'complete', 'delivered', d, 'goal', g);
  END IF;

  d := d + 1;
  UPDATE servers
  SET listing_popup_impressions_delivered = d,
      listing_popup_active = (d < g)
  WHERE server_id = p_server_id;

  RETURN json_build_object(
    'ok', true,
    'delivered', d,
    'goal', g,
    'complete', d >= g
  );
END;
$$;
