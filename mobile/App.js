import { DefaultTheme, NavigationContainer } from "@react-navigation/native";
import { createNativeStackNavigator } from "@react-navigation/native-stack";
import { useEffect, useState } from "react";
import { ActivityIndicator, View } from "react-native";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { api, getToken, setToken } from "./src/api";
import {
  ContactEditScreen,
  ContactsScreen,
  GroupScreen,
  HomeScreen,
  LiveScreen,
  LoginScreen,
  ProfileScreen,
  RegisterScreen,
  SafeScreen,
  StartScreen,
  TripsScreen,
} from "./src/screens";
import { EmergencyRow, Phone, Stage, colors } from "./src/ui";

const Stack = createNativeStackNavigator();

const theme = {
  ...DefaultTheme,
  colors: { ...DefaultTheme.colors, background: colors.phone, card: colors.phone, text: colors.ink, primary: colors.coral },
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
      <SafeAreaProvider>
        <Stage>
          <Phone>
            <View style={{ flex: 1, alignItems: "center", justifyContent: "center" }}>
              <ActivityIndicator color={colors.coral} />
            </View>
          </Phone>
        </Stage>
      </SafeAreaProvider>
    );
  }

  return (
    <SafeAreaProvider>
      <Stage>
        <Phone>
          <EmergencyRow />
          <View style={{ flex: 1 }}>
          <NavigationContainer theme={theme}>
      <Stack.Navigator
        screenOptions={{
          headerStyle: { backgroundColor: colors.phone },
          headerTintColor: colors.ink,
          headerShadowVisible: false,
          contentStyle: { backgroundColor: colors.phone },
        }}
      >
        {account ? (
          <>
            <Stack.Screen name="Home" options={{ headerShown: false }}>
              {(props) => <HomeScreen {...props} account={account} onSignedOut={() => setAccount(null)} />}
            </Stack.Screen>
            <Stack.Screen name="Trips" component={TripsScreen} options={{ headerShown: false }} />
            <Stack.Screen name="Profile" options={{ headerShown: false }}>
              {(props) => <ProfileScreen {...props} onSignedOut={() => setAccount(null)} />}
            </Stack.Screen>
            <Stack.Screen name="Start" component={StartScreen} options={{ title: "Start a session" }} />
            <Stack.Screen name="Safe" component={SafeScreen} options={{ title: "Somewhere safe" }} />
            <Stack.Screen name="Live" component={LiveScreen} options={{ title: "Your trip" }} />
            <Stack.Screen name="Group" component={GroupScreen} options={{ title: "Group Mode" }} />
            <Stack.Screen name="Contacts" component={ContactsScreen} options={{ headerShown: false }} />
            <Stack.Screen name="ContactEdit" component={ContactEditScreen} options={{ title: "Edit" }} />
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
          </View>
        </Phone>
      </Stage>
    </SafeAreaProvider>
  );
}
