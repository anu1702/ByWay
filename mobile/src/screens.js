import { useEffect, useState } from "react";
import { FlatList, Pressable, ScrollView, Text, View } from "react-native";
import * as Location from "expo-location";

import { api, setToken } from "./api";
import { Button, Card, Field, Muted, Screen, Title, colors } from "./ui";

function ErrorLine({ error }) {
  if (!error) return null;
  return <Text style={{ color: colors.coral }}>{error}</Text>;
}

export function LoginScreen({ navigation, onSignedIn }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function signIn(body) {
    setBusy(true);
    setError("");
    try {
      const account = await api("/api/login/", { method: "POST", body });
      await setToken(account.token);
      onSignedIn(account);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen>
      <Title>Byway</Title>
      <Muted>A companion who checks on the trip. The Django app stays on the website.</Muted>
      <Field value={username} onChangeText={setUsername} placeholder="Username" />
      <Field value={password} onChangeText={setPassword} placeholder="Password" secureTextEntry />
      <ErrorLine error={error} />
      <Button label="Sign in" disabled={busy} onPress={() => signIn({ username, password })} />
      <Button label="Use demo mode" ghost disabled={busy} onPress={() => signIn({ demo: true })} />
      <Button label="Create an account" ghost onPress={() => navigation.navigate("Register")} />
    </Screen>
  );
}

export function RegisterScreen({ navigation, onSignedIn }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  async function register() {
    setError("");
    try {
      const account = await api("/api/register/", { method: "POST", body: { username, password } });
      await setToken(account.token);
      onSignedIn(account);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <Screen>
      <Title>Create account</Title>
      <Field value={username} onChangeText={setUsername} placeholder="Username" />
      <Field value={password} onChangeText={setPassword} placeholder="Password" secureTextEntry />
      <ErrorLine error={error} />
      <Button label="Create account" onPress={register} />
      <Button label="Back" ghost onPress={() => navigation.goBack()} />
    </Screen>
  );
}

export function HomeScreen({ navigation, account, onSignedOut }) {
  return (
    <Screen>
      <Title>Hi, {account.name}</Title>
      <Muted>Same trips, check-ins, and safe places as the Django app.</Muted>
      <Card
        title="Start a Safety Session"
        body="Walk, cycle, transit, or rideshare."
        onPress={() => navigation.navigate("Start")}
      />
      <Card
        title="Take me somewhere safe"
        body="Open places near you."
        onPress={() => navigation.navigate("Safe")}
      />
      <Card
        title="Group Mode"
        body="Leave together. Ready spots, not live locations."
        onPress={() => navigation.navigate("Group")}
      />
      <Card title="Contacts" body="People Byway can share a trip with." onPress={() => navigation.navigate("Contacts")} />
      {account.active_session ? (
        <Button label="Continue the open trip" onPress={() => navigation.navigate("Live", { sessionId: account.active_session })} />
      ) : null}
      <Button
        label="Sign out"
        ghost
        onPress={async () => {
          await setToken(null);
          onSignedOut();
        }}
      />
    </Screen>
  );
}

const TYPES = [
  ["walk", "Walk"],
  ["cycle", "Cycle"],
  ["transit", "Transit"],
  ["rideshare", "Rideshare"],
];

function ChoiceRow({ options, value, onChange }) {
  return (
    <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
      {options.map(([id, label]) => (
        <Pressable
          key={id}
          onPress={() => onChange(id)}
          style={{
            paddingVertical: 10,
            paddingHorizontal: 14,
            borderRadius: 14,
            backgroundColor: value === id ? colors.coral : colors.card,
          }}
        >
          <Text style={{ color: value === id ? "#2a1210" : colors.ink, fontWeight: "700" }}>{label}</Text>
        </Pressable>
      ))}
    </View>
  );
}

export function StartScreen({ navigation }) {
  const [tripType, setTripType] = useState("walk");
  const [monitoring, setMonitoring] = useState("balanced");
  const [destination, setDestination] = useState("");
  const [places, setPlaces] = useState([]);
  const [chosen, setChosen] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function findPlaces() {
    setError("");
    setBusy(true);
    try {
      const data = await api("/api/places/search/", { method: "POST", body: { query: destination } });
      setPlaces(data.places || []);
      setChosen(data.places && data.places[0] ? data.places[0] : null);
      if (data.error) setError(data.error);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function start() {
    setError("");
    const place = chosen || null;
    const name = place ? place.name : destination.trim();
    if (!name) {
      setError("Add a destination.");
      return;
    }
    setBusy(true);
    try {
      const session = await api("/api/sessions/", {
        method: "POST",
        body: {
          trip_type: tripType,
          monitoring,
          destination: name,
          place_label: place ? place.name : "",
          place_latitude: place ? place.latitude : null,
          place_longitude: place ? place.longitude : null,
        },
      });
      navigation.replace("Live", { sessionId: session.id });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen>
      <ScrollView contentContainerStyle={{ gap: 12 }}>
        <Title>Start a session</Title>
        <ChoiceRow options={TYPES} value={tripType} onChange={setTripType} />
        <Field value={destination} onChangeText={setDestination} placeholder="Where are you going?" />
        <Button label="Find places" ghost disabled={busy} onPress={findPlaces} />
        {places.map((place) => (
          <Card
            key={`${place.name}-${place.latitude}`}
            title={place.name}
            body={place.label || ""}
            onPress={() => {
              setChosen(place);
              setDestination(place.name);
            }}
          />
        ))}
        <Muted>Monitoring</Muted>
        <ChoiceRow
          options={[
            ["cautious", "Cautious"],
            ["balanced", "Balanced"],
            ["calm", "Calm"],
          ]}
          value={monitoring}
          onChange={setMonitoring}
        />
        <ErrorLine error={error} />
        <Button label="Start Session" disabled={busy} onPress={start} />
      </ScrollView>
    </Screen>
  );
}

async function here() {
  const permission = await Location.requestForegroundPermissionsAsync();
  if (!permission.granted) throw new Error("Location was not allowed.");
  const position = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
  return {
    latitude: position.coords.latitude,
    longitude: position.coords.longitude,
    accuracy: position.coords.accuracy,
  };
}

export function SafeScreen({ navigation }) {
  const [places, setPlaces] = useState([]);
  const [status, setStatus] = useState("Finding places");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function search() {
    setBusy(true);
    setError("");
    setStatus("Finding places");
    try {
      const point = await here();
      const data = await api("/api/safe/search/", { method: "POST", body: point });
      setPlaces(data.places || []);
      setStatus(data.places && data.places.length ? "Safe spaces near you" : data.error || "No open places turned up.");
    } catch (err) {
      setError(err.message);
      setStatus("Byway could not find your location. Share it to see safe spaces near you.");
    } finally {
      setBusy(false);
    }
  }

  async function go(place) {
    setBusy(true);
    try {
      const session = await api("/api/sessions/", {
        method: "POST",
        body: {
          trip_type: "walk",
          safe_trip: true,
          destination: place.name,
          place_label: place.name,
          place_latitude: place.latitude,
          place_longitude: place.longitude,
        },
      });
      navigation.replace("Live", { sessionId: session.id });
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <Screen>
      <Title>{status}</Title>
      <Muted>Closer places rank higher. You pick. A phone text is not sent.</Muted>
      <ErrorLine error={error} />
      {!places.length ? <Button label="Share my location" disabled={busy} onPress={search} /> : null}
      <FlatList
        data={places}
        keyExtractor={(place) => `${place.name}-${place.latitude}`}
        renderItem={({ item }) => (
          <Card title={item.name} body={item.label} onPress={() => go(item)} />
        )}
        contentContainerStyle={{ gap: 10, paddingBottom: 24 }}
      />
    </Screen>
  );
}

export function LiveScreen({ route, navigation }) {
  const { sessionId } = route.params;
  const [session, setSession] = useState(null);
  const [error, setError] = useState("");
  const [unsafe, setUnsafe] = useState(false);

  async function refresh() {
    const next = await api(`/api/sessions/${sessionId}/`);
    setSession(next);
    if (next.unsafe_active) setUnsafe(true);
  }

  useEffect(() => {
    let watch;
    let timer;
    let stopped = false;
    (async () => {
      try {
        await refresh();
        const permission = await Location.requestForegroundPermissionsAsync();
        if (!permission.granted || stopped) return;
        watch = await Location.watchPositionAsync(
          { accuracy: Location.Accuracy.High, timeInterval: 20000, distanceInterval: 15 },
          async (position) => {
            if (position.coords.accuracy > 100) return;
            try {
              const next = await api(`/api/sessions/${sessionId}/location/`, {
                method: "POST",
                body: {
                  latitude: position.coords.latitude,
                  longitude: position.coords.longitude,
                  accuracy: position.coords.accuracy,
                },
              });
              if (!stopped) {
                setSession(next);
                if (next.unsafe_active) setUnsafe(true);
              }
            } catch (err) {
              if (!stopped) setError(err.message);
            }
          }
        );
        timer = setInterval(() => {
          refresh().catch((err) => setError(err.message));
        }, 15000);
      } catch (err) {
        setError(err.message);
      }
    })();
    return () => {
      stopped = true;
      if (watch) watch.remove();
      if (timer) clearInterval(timer);
    };
  }, [sessionId]);

  async function answer(choice) {
    const next = await api(`/api/sessions/${sessionId}/answer/`, { method: "POST", body: { choice } });
    setSession(next);
    if (next.next === "unsafe" || next.unsafe_active) setUnsafe(true);
    if (next.next === "places") navigation.navigate("Safe");
  }

  async function end() {
    await api(`/api/sessions/${sessionId}/end/`, { method: "POST", body: {} });
    navigation.popToTop();
  }

  if (!session) {
    return (
      <Screen>
        <Title>Your trip</Title>
        <ErrorLine error={error} />
      </Screen>
    );
  }

  return (
    <Screen>
      <ScrollView contentContainerStyle={{ gap: 12 }}>
        <Title>{session.destination}</Title>
        <Muted>
          {session.trip_label} · {session.monitoring}. Location is used only while this screen is open.
        </Muted>
        {session.summary ? <Muted>{session.summary}</Muted> : null}
        {session.score ? (
          <Muted>
            Score {session.score.probability}. {session.score.decision}. {session.score.pattern}
            {session.score.explanation ? ` ${session.score.explanation}` : ""}
          </Muted>
        ) : null}
        {session.share_names && session.share_names.length ? (
          <Muted>Location is being shared with {session.share_names.join(", ")}. A phone text is not sent yet.</Muted>
        ) : null}
        {(session.steps || []).slice(0, 4).map((step) => (
          <Muted key={step.text}>{step.text}</Muted>
        ))}
        <ErrorLine error={error} />
        {session.checkin ? (
          <View style={{ gap: 8 }}>
            <Title>Check-in</Title>
            {session.checkin.choices.map((choice) => (
              <Button key={choice.id} label={choice.label} ghost={choice.id !== "ok"} onPress={() => answer(choice.id)} />
            ))}
          </View>
        ) : null}
        {unsafe ? (
          <View style={{ gap: 8 }}>
            <Title>Unsafe Mode</Title>
            <Muted>This trip is in Unsafe Mode. A phone text is not sent.</Muted>
            <Button
              label="End Unsafe Mode"
              onPress={async () => {
                const next = await api(`/api/sessions/${sessionId}/unsafe-end/`, { method: "POST", body: {} });
                setSession(next);
                setUnsafe(false);
              }}
            />
          </View>
        ) : null}
        <Button label="End session" ghost onPress={end} />
      </ScrollView>
    </Screen>
  );
}

export function ContactsScreen() {
  const [contacts, setContacts] = useState([]);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [error, setError] = useState("");

  async function load() {
    const data = await api("/api/contacts/");
    setContacts(data.contacts || []);
  }

  useEffect(() => {
    load().catch((err) => setError(err.message));
  }, []);

  async function add() {
    setError("");
    try {
      const data = await api("/api/contacts/", { method: "POST", body: { name, phone } });
      setContacts(data.contacts || []);
      setName("");
      setPhone("");
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <Screen>
      <Title>Contacts</Title>
      <Field value={name} onChangeText={setName} placeholder="Name" />
      <Field value={phone} onChangeText={setPhone} placeholder="Phone" />
      <ErrorLine error={error} />
      <Button label="Add contact" onPress={add} />
      <FlatList
        data={contacts}
        keyExtractor={(item) => String(item.id)}
        renderItem={({ item }) => (
          <Card title={item.name} body={item.preferred ? "Preferred" : "Contact"} onPress={() => {}} />
        )}
      />
    </Screen>
  );
}

export function GroupScreen() {
  const [group, setGroup] = useState(null);
  const [contacts, setContacts] = useState([]);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [error, setError] = useState("");

  async function load() {
    const [outing, people] = await Promise.all([api("/api/group/"), api("/api/contacts/")]);
    setGroup(outing);
    setContacts(people.contacts || []);
  }

  useEffect(() => {
    load().catch((err) => setError(err.message));
  }, []);

  async function invite(body) {
    setError("");
    try {
      setGroup(await api("/api/group/", { method: "POST", body }));
      setName("");
      setPhone("");
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <Screen>
      <ScrollView contentContainerStyle={{ gap: 12 }}>
        <Title>Group outing</Title>
        <Muted>{group && group.note}</Muted>
        {contacts.map((contact) => (
          <Button key={contact.id} label={`Invite ${contact.name}`} ghost onPress={() => invite({ contact_id: contact.id })} />
        ))}
        <Field value={name} onChangeText={setName} placeholder="Name" />
        <Field value={phone} onChangeText={setPhone} placeholder="Phone" />
        <Button label="Invite by name and phone" onPress={() => invite({ name, phone })} />
        <ErrorLine error={error} />
        {(group && group.members ? group.members : []).map((member) => (
          <Card key={member.name} title={member.name} body={member.detail} onPress={() => {}} />
        ))}
        {group && group.ready ? (
          <Button label="End the outing" ghost onPress={() => invite({ clear: true })} />
        ) : (
          <Muted>Invite someone to open the outing.</Muted>
        )}
      </ScrollView>
    </Screen>
  );
}
