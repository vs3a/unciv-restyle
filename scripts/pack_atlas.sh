#!/usr/bin/env bash
# NOTE: never strip whitespace: Unciv sizes tile images by region width and ignores atlas offsets,
# so trimmed thin sprites (edges, rivers) get stretched across the whole hex.
# Pre-pack unpacked sprites into a libGDX atlas so Unciv never repacks at startup (and Android works).
# Usage: scripts/pack_atlas.sh <sprites_dir containing TileSets/> <mod_dir>
set -e
src="$1"; mod="$2"; tmp="work/pack_in"
rm -rf "$tmp" && mkdir -p "$tmp" && cp -r "$src"/TileSets "$tmp"/
cat > "$tmp/pack.json" <<'EOF'
{
  "maxWidth": 2048, "maxHeight": 2048, "pot": true, "combineSubdirectories": true,
  "stripWhitespaceX": false, "stripWhitespaceY": false,
  "paddingX": 8, "paddingY": 8, "duplicatePadding": true, "bleed": true, "fast": true,
  "filterMin": "MipMapLinearLinear", "filterMag": "Linear"
}
EOF
rm -rf "$mod" && mkdir -p "$mod"
"/d/GAMES/Unciv/jre/bin/java.exe" -cp "D:/GAMES/Unciv/Unciv.jar" \
  com.badlogic.gdx.tools.texturepacker.TexturePacker "$tmp" "$mod" game
printf '[game]' > "$mod/Atlases.json"
