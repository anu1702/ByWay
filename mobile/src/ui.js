import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";

export const colors = {
  bg: "#f7f6f3",
  card: "#ffffff",
  ink: "#1c211e",
  muted: "#5e675f",
  coral: "#1b5e52",
  line: "#e3e0d8",
};

export function Screen({ children }) {
  return <View style={styles.screen}>{children}</View>;
}

export function Title({ children }) {
  return <Text style={styles.title}>{children}</Text>;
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
    <Pressable onPress={onPress} style={styles.card}>
      <Text style={styles.cardTitle}>{title}</Text>
      <Text style={styles.muted}>{body}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg, padding: 20, gap: 12 },
  title: { color: colors.ink, fontSize: 32, fontWeight: "700" },
  muted: { color: colors.muted, fontSize: 15, lineHeight: 21 },
  field: {
    backgroundColor: colors.card,
    color: colors.ink,
    borderRadius: 14,
    paddingHorizontal: 14,
    paddingVertical: 14,
    fontSize: 16,
  },
  button: {
    backgroundColor: colors.coral,
    borderRadius: 16,
    minHeight: 52,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 16,
  },
  ghost: { backgroundColor: colors.card, borderWidth: 1, borderColor: colors.line },
  disabled: { opacity: 0.5 },
  buttonText: { color: "#ffffff", fontWeight: "700", fontSize: 16 },
  ghostText: { color: colors.ink },
  card: { backgroundColor: colors.card, borderRadius: 18, padding: 16, gap: 6 },
  cardTitle: { color: colors.ink, fontSize: 18, fontWeight: "700" },
});
