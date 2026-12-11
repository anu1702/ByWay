import { Alert, Linking, Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import Svg, { Circle, Path } from "react-native-svg";

export const colors = {
  bg: "#e7e5df",
  phone: "#f7f6f3",
  card: "#ffffff",
  ink: "#1c211e",
  muted: "#5e675f",
  coral: "#1b5e52",
  deep: "#13463d",
  hero: "#143f36",
  line: "#e3e0d8",
  tint: "#e7f2ee",
  sos: "#9b3048",
};

const font = "Avenir Next";

export function Stage({ children }) {
  return <View style={styles.stage}>{children}</View>;
}

const ICONS = {
  home: "M4 10.5 12 4l8 6.5V20a1 1 0 0 1-1 1h-5v-6H10v6H5a1 1 0 0 1-1-1v-9.5Z",
  trips: "M6 7h12v2H6V7Zm0 4h12v2H6v-2Zm0 4h8v2H6v-2Z",
  plus: "M11 5h2v14h-2V5Zm-6 6h14v2H5v-2Z",
  contacts:
    "M8 11a3 3 0 1 1 0-6 3 3 0 0 1 0 6Zm8 1a2.5 2.5 0 1 1 0-5 2.5 2.5 0 0 1 0 5ZM3 19c.4-2.6 2.6-4 5-4s4.6 1.4 5 4H3Zm10 .1c.2-1.6 1-2.9 2.2-3.8 1.2.2 2.5.9 3.3 2.2.4.7.6 1.4.6 2.1H13Z",
  profile: "M12 12a4 4 0 1 0-4-4 4 4 0 0 0 4 4Zm0 2c-3.3 0-7 1.6-7 4v1h14v-1c0-2.4-3.7-4-7-4Z",
  pin: "M12 2a7 7 0 0 0-7 7c0 5.2 7 13 7 13s7-7.8 7-13a7 7 0 0 0-7-7Zm0 9.5A2.5 2.5 0 1 1 14.5 9 2.5 2.5 0 0 1 12 11.5Z",
  people:
    "M8 11a3 3 0 1 1 0-6 3 3 0 0 1 0 6Zm8 1a2.5 2.5 0 1 1 0-5 2.5 2.5 0 0 1 0 5ZM3.5 19c.4-2.4 2.4-3.8 4.5-3.8s4.1 1.4 4.5 3.8h-9Zm9.2-.2c.3-1.5 1.2-2.7 2.5-3.4 1.6.3 3.2 1.3 3.8 3.4h-6.3Z",
  doc: "M7 3h8l4 4v14a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Zm7 1.5V8h3.5L14 4.5ZM8 12h8v1.6H8V12Zm0 3.4h6v1.6H8v-1.6Z",
  play: "M9 7.5v9l8-4.5-8-4.5Z",
};

export function Icon({ name, size = 22, color = colors.ink }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24">
      <Path d={ICONS[name]} fill={color} />
    </Svg>
  );
}

export function Phone({ children }) {
  const insets = useSafeAreaInsets();
  return (
    <View style={[styles.phone, { paddingTop: insets.top, paddingBottom: insets.bottom }]}>{children}</View>
  );
}

export function EmergencyRow() {
  return (
    <View style={styles.emergency}>
      <Pressable
        style={styles.sos}
        onPress={() =>
          Alert.alert(
            "Unsafe Mode",
            "This phone build does not start a recording. Unsafe Mode recording stays on the website. Call 911 only opens the phone dialer."
          )
        }
      >
        <Text style={styles.sosLabel}>SOS</Text>
        <Text style={styles.sosSmall}>Unsafe Mode</Text>
      </Pressable>
      <Pressable style={styles.call} onPress={() => Linking.openURL("tel:911")}>
        <Text style={styles.callLabel}>Call 911</Text>
      </Pressable>
    </View>
  );
}

export function Screen({ children, footer, dark }) {
  const tone = dark ? { backgroundColor: "#1c211e" } : null;
  return (
    <View style={[styles.screenWrap, tone]}>
      <View style={[styles.screen, tone]}>{children}</View>
      {footer}
    </View>
  );
}

export function Brand() {
  return (
    <View style={styles.brandRow}>
      <Svg width={28} height={28} viewBox="0 0 24 24">
        <Circle cx="9" cy="12" r="5.5" fill={colors.coral} />
        <Circle cx="15.5" cy="12" r="5.5" fill="none" stroke={colors.ink} strokeWidth={1.8} />
      </Svg>
      <Text style={styles.brand}>Byway</Text>
    </View>
  );
}

export function Title({ children }) {
  return <Text style={styles.title}>{children}</Text>;
}

export function Hello({ children }) {
  return <Text style={styles.hello}>{children}</Text>;
}

export function Headline({ children }) {
  return <Text style={styles.headline}>{children}</Text>;
}

export function Muted({ children }) {
  return <Text style={styles.muted}>{children}</Text>;
}

export function Field({ value, onChangeText, placeholder, secureTextEntry }) {
  return (
    <TextInput
      value={value}
      onChangeText={onChangeText}
      placeholder={placeholder}
      placeholderTextColor={colors.muted}
      secureTextEntry={secureTextEntry}
      autoCapitalize="none"
      style={styles.field}
    />
  );
}

export function Button({ label, onPress, ghost, disabled }) {
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      style={[styles.button, ghost && styles.ghost, disabled && styles.disabled]}
    >
      <Text style={[styles.buttonText, ghost && styles.ghostText]}>{label}</Text>
    </Pressable>
  );
}

export function Card({ title, body, onPress }) {
  return (
    <Pressable onPress={onPress} style={styles.quiet}>
      <View style={{ flex: 1, gap: 4 }}>
        <Text style={styles.cardTitle}>{title}</Text>
        {body ? <Text style={styles.cardBody}>{body}</Text> : null}
      </View>
    </Pressable>
  );
}

export function HeroCard({ title, body, onPress }) {
  return (
    <Pressable onPress={onPress} style={styles.hero}>
      <View style={styles.play}>
        <Icon name="play" size={22} color={colors.hero} />
      </View>
      <View style={{ flex: 1, gap: 4 }}>
        <Text style={styles.heroTitle}>{title}</Text>
        <Text style={styles.heroBody}>{body}</Text>
      </View>
    </Pressable>
  );
}

export function QuietCard({ title, body, onPress, icon }) {
  return (
    <Pressable onPress={onPress} style={styles.quiet}>
      <View style={styles.glyph}>
        <Icon name={icon} size={22} color={colors.deep} />
      </View>
      <View style={{ flex: 1, gap: 4 }}>
        <Text style={styles.cardTitle}>{title}</Text>
        <Text style={styles.cardBody}>{body}</Text>
      </View>
    </Pressable>
  );
}

export function ChoiceGrid({ options, value, onChange }) {
  return (
    <View style={styles.typeGrid}>
      {options.map(([id, label]) => {
        const selected = value === id;
        return (
          <Pressable key={id} onPress={() => onChange(id)} style={[styles.type, selected && styles.typeOn]}>
            <Text style={[styles.typeText, selected && styles.typeTextOn]}>{label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

function TabItem({ icon, label, on, onPress }) {
  const color = on ? colors.coral : "#7a827c";
  return (
    <Pressable style={styles.tab} onPress={onPress}>
      <Icon name={icon} size={22} color={color} />
      <Text style={[styles.tabLabel, on && styles.tabLabelOn]}>{label}</Text>
    </Pressable>
  );
}

export function TabBar({ current, onHome, onTrips, onStart, onContacts, onProfile }) {
  return (
    <View style={styles.tabbar}>
      <TabItem icon="home" label="Home" on={current === "home"} onPress={onHome} />
      <TabItem icon="trips" label="Trips" on={current === "trips"} onPress={onTrips} />
      <Pressable style={styles.plus} onPress={onStart} accessibilityLabel="Start safety session">
        <Icon name="plus" size={26} color="#ffffff" />
      </Pressable>
      <TabItem icon="contacts" label="Contacts" on={current === "contacts"} onPress={onContacts} />
      <TabItem icon="profile" label="Profile" on={current === "profile"} onPress={onProfile} />
    </View>
  );
}

export function MonitorRow({ options, value, onChange }) {
  return (
    <View style={styles.monitor}>
      {options.map(([id, label]) => {
        const selected = value === id;
        return (
          <Pressable key={id} onPress={() => onChange(id)} style={[styles.monitorItem, selected && styles.typeOn]}>
            <Text style={[styles.monitorText, selected && styles.typeTextOn]}>{label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  stage: { flex: 1, backgroundColor: colors.phone },
  phone: { flex: 1, width: "100%", backgroundColor: colors.phone },
  emergency: { flexDirection: "row", gap: 8, marginTop: 12, marginHorizontal: 16 },
  sos: {
    flex: 1.2,
    minHeight: 52,
    borderRadius: 16,
    backgroundColor: colors.sos,
    alignItems: "center",
    justifyContent: "center",
  },
  sosLabel: { color: "#ffffff", fontFamily: font, fontWeight: "800", letterSpacing: 1.2, fontSize: 16 },
  sosSmall: { color: "rgba(255,255,255,0.92)", fontFamily: font, fontWeight: "700", fontSize: 12 },
  call: {
    flex: 0.8,
    minHeight: 52,
    borderRadius: 16,
    backgroundColor: colors.card,
    borderWidth: 1.5,
    borderColor: "#e4c9cf",
    alignItems: "center",
    justifyContent: "center",
  },
  callLabel: { color: colors.sos, fontFamily: font, fontWeight: "800", fontSize: 16 },
  screenWrap: { flex: 1, backgroundColor: colors.phone },
  screen: { flex: 1, backgroundColor: colors.phone, paddingHorizontal: 20, paddingTop: 22, paddingBottom: 24, gap: 12 },
  brandRow: { flexDirection: "row", alignItems: "center", gap: 8 },
  logo: { width: 28, height: 28 },
  logoFill: {
    position: "absolute",
    left: 0,
    top: 5,
    width: 16,
    height: 16,
    borderRadius: 8,
    backgroundColor: colors.coral,
  },
  logoRing: {
    position: "absolute",
    left: 10,
    top: 5,
    width: 16,
    height: 16,
    borderRadius: 8,
    borderWidth: 1.8,
    borderColor: colors.ink,
  },
  brand: { color: colors.ink, fontFamily: font, fontSize: 22, fontWeight: "700", letterSpacing: -0.4 },
  title: { color: colors.ink, fontFamily: font, fontSize: 32, fontWeight: "700", letterSpacing: -0.8 },
  hello: { color: colors.ink, fontFamily: font, fontSize: 27, fontWeight: "700", letterSpacing: -0.8, marginTop: 28, marginBottom: 6 },
  headline: {
    color: colors.ink,
    fontFamily: font,
    fontSize: 25,
    fontWeight: "700",
    letterSpacing: -0.6,
    lineHeight: 30,
    maxWidth: 250,
    marginBottom: 22,
  },
  muted: { color: colors.muted, fontFamily: font, fontSize: 15, lineHeight: 21 },
  field: {
    backgroundColor: colors.card,
    color: colors.ink,
    borderRadius: 16,
    borderWidth: 1.5,
    borderColor: colors.line,
    paddingHorizontal: 14,
    minHeight: 52,
    fontSize: 16,
    fontFamily: font,
  },
  button: {
    backgroundColor: colors.coral,
    borderRadius: 16,
    minHeight: 54,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 16,
  },
  ghost: { backgroundColor: colors.card, borderWidth: 1.5, borderColor: colors.line },
  disabled: { opacity: 0.5 },
  buttonText: { color: "#ffffff", fontFamily: font, fontWeight: "700", fontSize: 16 },
  ghostText: { color: colors.ink },
  hero: {
    minHeight: 108,
    borderRadius: 22,
    backgroundColor: colors.hero,
    padding: 18,
    flexDirection: "row",
    alignItems: "center",
    gap: 14,
  },
  play: {
    width: 54,
    height: 54,
    borderRadius: 27,
    backgroundColor: "#ffffff",
    alignItems: "center",
    justifyContent: "center",
  },
  playTriangle: {
    width: 0,
    height: 0,
    marginLeft: 4,
    borderTopWidth: 8,
    borderBottomWidth: 8,
    borderLeftWidth: 13,
    borderTopColor: "transparent",
    borderBottomColor: "transparent",
    borderLeftColor: colors.hero,
  },
  heroTitle: { color: colors.phone, fontFamily: font, fontWeight: "700", fontSize: 17 },
  heroBody: { color: "rgba(247,246,243,0.78)", fontFamily: font, fontSize: 14 },
  quiet: {
    minHeight: 84,
    borderRadius: 22,
    backgroundColor: colors.card,
    padding: 18,
    flexDirection: "row",
    alignItems: "center",
    gap: 14,
    shadowColor: "#1c211e",
    shadowOpacity: 0.06,
    shadowRadius: 14,
    shadowOffset: { width: 0, height: 8 },
  },
  glyph: {
    width: 46,
    height: 46,
    borderRadius: 16,
    backgroundColor: colors.tint,
    alignItems: "center",
    justifyContent: "center",
  },
  glyphMark: { color: colors.deep, fontFamily: font, fontWeight: "700", fontSize: 18 },
  cardTitle: { color: colors.ink, fontFamily: font, fontSize: 17, fontWeight: "700" },
  cardBody: { color: colors.muted, fontFamily: font, fontSize: 14, lineHeight: 19 },
  typeGrid: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  type: {
    width: "48%",
    minHeight: 72,
    borderRadius: 16,
    backgroundColor: colors.card,
    borderWidth: 1.5,
    borderColor: colors.line,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 8,
  },
  typeOn: { borderColor: colors.coral, backgroundColor: colors.tint },
  typeText: { color: colors.ink, fontFamily: font, fontWeight: "600", fontSize: 15 },
  typeTextOn: { color: colors.deep },
  tabbar: {
    flexDirection: "row",
    alignItems: "flex-end",
    justifyContent: "space-around",
    paddingTop: 8,
    paddingBottom: 16,
    paddingHorizontal: 18,
    backgroundColor: colors.phone,
    borderTopWidth: 1,
    borderTopColor: colors.line,
  },
  tab: { flex: 1, alignItems: "center", gap: 4, minHeight: 48 },
  tabLabel: { color: "#7a827c", fontFamily: font, fontSize: 11 },
  tabLabelOn: { color: colors.coral, fontWeight: "700" },
  plus: {
    width: 58,
    height: 58,
    marginTop: -28,
    borderRadius: 29,
    backgroundColor: colors.coral,
    alignItems: "center",
    justifyContent: "center",
  },
  monitor: { flexDirection: "row", gap: 8 },
  monitorItem: {
    flex: 1,
    minHeight: 48,
    borderRadius: 16,
    backgroundColor: colors.card,
    borderWidth: 1.5,
    borderColor: colors.line,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 4,
  },
  monitorText: { color: colors.ink, fontFamily: font, fontWeight: "600", fontSize: 13, textAlign: "center" },
});
