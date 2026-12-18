// Independent candidate capture, not run; bbox = archived domain + buffer.
// Includes neighbouring assets; preserve original IDs, tags, nodes and geometry.
[out:json][timeout:120];
(
  way["aerialway"](42.497,1.591,42.600,1.756);
  node["aerialway"="station"](42.497,1.591,42.600,1.756);
  way["landuse"="winter_sports"](42.497,1.591,42.600,1.756);
  relation["landuse"="winter_sports"](42.497,1.591,42.600,1.756);
);
out body geom;
