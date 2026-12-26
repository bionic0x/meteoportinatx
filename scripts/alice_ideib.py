"""ALICE: screen a WGS84 envelope against IDEIB flood polygons.

python scripts/alice_ideib.py WEST SOUTH EAST NORTH
python scripts/alice_ideib.py --geojson tests/fixtures/alice/portinatx_83.geojson
Counts intersecting features, not area, depth or observed flooding.
Zero hits do not establish coverage or absence of risk.
"""
import argparse
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

SERVICE = ("https://ideib.caib.es/geoserveis/rest/services/public/"
           "GOIB_Aigua_ZonesInundables_IB/MapServer")
LAYERS = {
    1: ("approved", "preferred_flow"),
    2: ("approved", "T500"),
    27: ("pending", "preferred_flow"),
    32: ("pending", "T500"),
    33: ("potential", "ZPI"),
}


def request(path, **params):
    url = SERVICE + path + "?" + urlencode(dict(params, f="json"))
    with urlopen(url, timeout=30) as response:
        data = json.load(response)
    if "error" in data:
        raise ValueError(data["error"])
    return data


def screen(bounds, fetch=request):
    west, south, east, north = bounds
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("Invalid WGS84 envelope")
    return _query(",".join(map(str, bounds)), "esriGeometryEnvelope",
                  {"bbox_wgs84": bounds}, fetch)


def _polygon(collection):
    """Single simple exterior ring. Input IDs are local to the supplied file."""
    if collection.get("type") != "FeatureCollection" or "crs" in collection:
        raise ValueError("Expected RFC 7946 FeatureCollection")
    feature, = collection["features"]
    geometry = feature["geometry"]
    if feature["type"] != "Feature" or geometry["type"] != "Polygon":
        raise ValueError("Expected one Polygon")
    ring, = geometry["coordinates"]
    if len(ring) < 4 or ring[0] != ring[-1]:
        raise ValueError("Expected closed ring")
    for x, y in ring:
        if (type(x) not in (int, float) or type(y) not in (int, float)
                or not (-180 <= x <= 180 and -90 <= y <= 90)):
            raise ValueError("Invalid WGS84 position")
    xs, ys = zip(*ring)
    if max(xs) - min(xs) >= 180:
        raise ValueError("Unsupported longitude span")
    x0, y0 = ring[0]
    signed = sum((x - x0) * (v - y0) - (u - x0) * (y - y0)
                 for (x, y), (u, v) in zip(ring, ring[1:]))
    if not signed:
        raise ValueError("Degenerate ring")
    return feature, ring, signed, xs, ys


def identify(collection, fetch=request):
    """Match current IDEIB records, without claiming historical provenance."""
    feature, ring, *_ = _polygon(collection)
    props = feature["properties"]
    oid = props["OBJECTID"]
    area = props["SHAPE.AREA"]
    if (type(oid) is not int or oid != feature.get("id", oid)
            or type(area) not in (int, float) or not 0 < area < float("inf")):
        raise ValueError("Invalid source attributes")
    matches = []
    for layer in LAYERS:
        result = fetch(f"/{layer}/query", objectIds=oid, outFields="*",
                       outSR=4326, returnGeometry="true")
        records = result["features"]
        if (result.get("exceededTransferLimit") or not isinstance(records, list)
                or len(records) > 1):
            raise ValueError(f"Incomplete or ambiguous response from {layer}")
        if not records:
            continue
        if result["spatialReference"]["wkid"] != 4326:
            raise ValueError("Unexpected CRS")
        candidate = records[0]
        attrs = candidate["attributes"]
        if attrs["OBJECTID"] != oid:
            raise ValueError("Unexpected object ID")
        rings = candidate["geometry"]["rings"]
        if not rings or any(len(r) < 4 or r[0] != r[-1] for r in rings):
            raise ValueError("Invalid candidate geometry")
        if len(rings) != 1 or len(rings[0]) != len(ring):
            continue
        other = rings[0][:-1]
        # Allow a different starting vertex and reversed winding.
        n = len(other)
        if any(all(abs(x - other[(start + step * i) % n][axis]) <= 1e-8
                   for i, point in enumerate(ring[:-1])
                   for axis, x in enumerate(point))
               for start in range(n) for step in (1, -1)):
            if not abs(attrs["SHAPE.AREA"] - area) <= 0.01:
                raise ValueError("Geometry matches but area differs")
            matches.append(layer)
    return dict(service=SERVICE, object_id=oid, checked_layers=list(LAYERS),
                matching_layers=matches, unique_match=len(matches) == 1)


def screen_polygon(collection, fetch=request):
    feature, ring, signed, xs, ys = _polygon(collection)
    # ArcGIS exterior rings run clockwise.
    polygon = {"rings": [ring[::-1] if signed > 0 else ring],
               "spatialReference": {"wkid": 4326}}
    context = dict(input_feature_id=feature.get("id"), input_layer=None,
                   bbox_wgs84=[min(xs), min(ys), max(xs), max(ys)])
    return _query(json.dumps(polygon, separators=(",", ":")), "esriGeometryPolygon",
                  context, fetch)


def _query(shape, shape_type, context, fetch):
    rows = []
    for layer, (status, kind) in LAYERS.items():
        path = f"/{layer}"
        meta = fetch(path)
        if meta.get("geometryType") != "esriGeometryPolygon" or meta.get("id") != layer:
            raise ValueError(f"Unexpected IDEIB layer {layer}")
        result = fetch(
            path + "/query", where="1=1", geometry=shape,
            geometryType=shape_type, inSR=4326,
            spatialRel="esriSpatialRelIntersects", returnCountOnly="true",
        )
        count = result.get("count")
        if type(count) is not int or count < 0 or result.get("exceededTransferLimit"):
            raise ValueError(f"Invalid count for layer {layer}")
        rows.append(dict(layer=layer, name=meta["name"], status=status,
                         kind=kind, intersecting_features=count))
    return dict(service=SERVICE, **context, query_type=shape_type, layers=rows,
                coverage="unverified", use="screening_only")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bounds", nargs="*", type=float)
    parser.add_argument("--geojson", type=Path)
    parser.add_argument("--identify", action="store_true")
    args = parser.parse_args()
    if args.geojson and not args.bounds:
        data = json.loads(args.geojson.read_text(encoding="utf-8"))
        report = identify(data) if args.identify else screen_polygon(data)
    elif not args.identify and not args.geojson and len(args.bounds) == 4:
        report = screen(args.bounds)
    else:
        parser.error("Provide WEST SOUTH EAST NORTH or --geojson FILE")
    print(json.dumps(report, ensure_ascii=False))
