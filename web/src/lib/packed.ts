/** The files of the map travel as whole numbers, each point as the step from the one before (`packed` in pipeline/shapes.py). */
type Part = number[] | Part[];
type Packed = { grid: number; packed: [GeoJSON.GeoJsonProperties, "LineString" | "MultiLineString" | "Polygon" | "MultiPolygon", Part][] };

export function unpacked(one: Packed | GeoJSON.FeatureCollection): GeoJSON.FeatureCollection {
  if (!("packed" in one)) return one;
  const grid = 10 ** one.grid;
  return { type: "FeatureCollection", features: one.packed.map(([properties, type, parts]) => {
    let x = 0, y = 0; const closed = type.endsWith("Polygon");
    const open = (part: Part): unknown => {
      if (typeof part[0] !== "number") return (part as Part[]).map(open);
      const line: number[][] = []; for (let i = 0; i < part.length; i += 2) { x += part[i] as number; y += part[i + 1] as number; line.push([x / grid, y / grid]); }
      if (closed) line.push(line[0]);
      return line;
    };
    return { type: "Feature", properties, geometry: { type, coordinates: open(parts) } as GeoJSON.Geometry };
  }) };
}
