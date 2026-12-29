# Supergraphics Redesign — Mockups

Three standalone HTML concepts exploring a retro-70s **Supergraphics** direction
(ref: Evan Collins' "Supergraphic Ultramodern" are.na board). Open each file
directly in a browser — no build step, no dependencies (fonts load from Google
Fonts when online; degrade to system fonts offline).

All three use real site content (compliance banner, hero copy, feature cards,
price-comparison data with actual Utah dispensaries) so the aesthetic can be
judged on the actual UI. Placeholder frames mark where real product/storefront
photography will slot in.

## Concepts

### `mockups/01-terminal.html` — Terminal
Civic/airport supergraphics. Cream field, one giant quarter-circle stripe arc
anchored to the hero corner, Helvetica-style type (Archivo), supersized price
numerals as graphic objects, stripes that bend 90° around card corners,
wayfinding-style section numbering. The most restrained of the three.

### `mockups/02-rainbow-ribbon.html` — Ribbon
A continuous multicolor stripe ribbon flows through the hero, curves through
the price-comparison band, and exits through the footer. Rounded bubble display
type (Baloo 2), arched photo windows for products — the signature supergraphics
framing device. Middle ground between fun and structured.

### `mockups/03-colorfield.html` — Color Field
Full-bleed flat color-block sections: burnt-orange hero with a concentric-circle
sunburst → cream product band → avocado dispensary band → cobalt review band →
chocolate footer. Cooper-Black-style display type (Shrikhand), hard drop
shadows, supersized leaf motifs. The boldest of the three.

## Next step

Pick a direction (or a mix of devices from several), then port the winner into
the Next.js frontend: new Tailwind tokens, shared SVG supergraphic components,
and section-by-section restyle.
