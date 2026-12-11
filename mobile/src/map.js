import { AppleMaps } from "expo-maps";
import { Platform, View } from "react-native";

const CAMPUS = { latitude: 40.1106, longitude: -88.2272 };

export const GROUP_SPOTS = {
  "Illini Union": { latitude: 40.109392, longitude: -88.227221 },
  "Main Library": { latitude: 40.1038, longitude: -88.2284 },
  "Grainger Library": { latitude: 40.112474, longitude: -88.22686 },
};

function point(latitude, longitude) {
  const lat = Number(latitude);
  const lng = Number(longitude);
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null;
  if (lat < -90 || lat > 90 || lng < -180 || lng > 180) return null;
  return { latitude: lat, longitude: lng };
}

function routeLine(route) {
  if (!Array.isArray(route)) return [];
  return route
    .map((item) => (Array.isArray(item) ? point(item[0], item[1]) : point(item && item.latitude, item && item.longitude)))
    .filter(Boolean);
}

function cameraFor(points) {
  if (!points.length) return { coordinates: CAMPUS, zoom: 14 };
  let minLat = points[0].latitude;
  let maxLat = minLat;
  let minLng = points[0].longitude;
  let maxLng = minLng;
  points.forEach((item) => {
    minLat = Math.min(minLat, item.latitude);
    maxLat = Math.max(maxLat, item.latitude);
    minLng = Math.min(minLng, item.longitude);
    maxLng = Math.max(maxLng, item.longitude);
  });
  const span = Math.max(maxLat - minLat, maxLng - minLng, 0.004);
  const zoom = span > 0.2 ? 11 : span > 0.08 ? 12 : span > 0.04 ? 13 : span > 0.015 ? 14 : 15;
  return {
    coordinates: { latitude: (minLat + maxLat) / 2, longitude: (minLng + maxLng) / 2 },
    zoom,
  };
}

export function TripMap({ route, path, you, destination, markers, color = "#1b5e52" }) {
  if (Platform.OS !== "ios") return null;
  const planned = routeLine(route);
  const walked = routeLine(path);
  const line = planned.length > 1 ? planned : walked;
  const pins = [];
  const here = you ? point(you.latitude, you.longitude) : null;
  const place = destination ? point(destination.latitude, destination.longitude) : null;
  if (here) pins.push({ id: "you", coordinates: here, title: "You", tintColor: "#1b5e52" });
  if (place) {
    pins.push({
      id: "destination",
      coordinates: place,
      title: destination.title || "Destination",
      tintColor: "#13463d",
    });
  }
  (markers || []).forEach((marker, index) => {
    const spot = point(marker.latitude, marker.longitude);
    if (!spot) return;
    pins.push({
      id: marker.id || `pin-${index}`,
      coordinates: spot,
      title: marker.title || "",
      tintColor: marker.color || "#1b5e52",
    });
  });
  const focus = [...line, ...walked, ...pins.map((pin) => pin.coordinates)];
  const camera = cameraFor(focus);
  return (
    <View style={{ height: 260, borderRadius: 22, overflow: "hidden", backgroundColor: "#e7e5df" }}>
      <AppleMaps.View
        key={`${camera.zoom}-${focus.length}-${line.length}`}
        style={{ width: "100%", height: 260 }}
        cameraPosition={camera}
        markers={pins}
        polylines={line.length > 1 ? [{ id: "route", coordinates: line, color, width: 5 }] : []}
      />
    </View>
  );
}
