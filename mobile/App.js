import { DefaultTheme, NavigationContainer } from "@react-navigation/native";
import { createNativeStackNavigator } from "@react-navigation/native-stack";
import { useEffect, useState } from "react";
import { ActivityIndicator, View } from "react-native";

import { api, getToken, setToken } from "./src/api";
import {
  ContactsScreen,
  GroupScreen,
  HomeScreen,
  LiveScreen,
  LoginScreen,
  RegisterScreen,
  SafeScreen,
  StartScreen,
} from "./src/screens";
import { colors } from "./src/ui";

const Stack = createNativeStackNavigator();

const theme = {
  ...DefaultTheme,
  colors: { ...DefaultTheme.colors, background: colors.bg, card: colors.bg, text: colors.ink, primary: colors.coral },
};

export default function App() {
  const [account, setAccount] = useState(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    (async () => {
      const token = await getToken();
      if (!token) {
        setReady(true);
        return;
      }
      try {
        setAccount(await api("/api/me/"));
      } catch (error) {
        await setToken(null);
      } finally {
        setReady(true);
      }
    })();
  }, []);

  if (!ready) {
    return (
      <View style={{ flex: 1, backgroundColor: colors.bg, alignItems: "center", justifyContent: "center" }}>
        <ActivityIndicator color={colors.coral} />
      </View>
    );
  }

  return (
    <NavigationContainer theme={theme}>
      <Stack.Navigator
        screenOptions={{
          headerStyle: { backgroundColor: colors.bg },
          headerTintColor: colors.ink,
          contentStyle: { backgroundColor: colors.bg },
        }}
      >
        {account ? (
          <>
            <Stack.Screen name="Home" options={{ title: "Byway" }}>
              {(props) => <HomeScreen {...props} account={account} onSignedOut={() => setAccount(null)} />}
            </Stack.Screen>
            <Stack.Screen name="Start" component={StartScreen} options={{ title: "Start a session" }} />
            <Stack.Screen name="Safe" component={SafeScreen} options={{ title: "Somewhere safe" }} />
            <Stack.Screen name="Live" component={LiveScreen} options={{ title: "Your trip" }} />
            <Stack.Screen name="Group" component={GroupScreen} options={{ title: "Group Mode" }} />
            <Stack.Screen name="Contacts" component={ContactsScreen} options={{ title: "Contacts" }} />
          </>
        ) : (
          <>
            <Stack.Screen name="Login" options={{ headerShown: false }}>
              {(props) => <LoginScreen {...props} onSignedIn={setAccount} />}
            </Stack.Screen>
            <Stack.Screen name="Register" options={{ title: "Register" }}>
              {(props) => <RegisterScreen {...props} onSignedIn={setAccount} />}
            </Stack.Screen>
          </>
        )}
      </Stack.Navigator>
    </NavigationContainer>
  );
}
