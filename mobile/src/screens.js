import { useEffect, useState } from "react";
import { FlatList, Pressable, ScrollView, Text, View } from "react-native";
import * as Location from "expo-location";

import { api, setToken } from "./api";
import { GROUP_SPOTS, TripMap } from "./map";
import { Brand, Button, Card, ChoiceGrid, Field, Headline, Hello, HeroCard, MonitorRow, Muted, QuietCard, Screen, TabBar, Title, colors } from "./ui";

function appTabs(navigation, current) {
  return (
    <TabBar
      current={current}
      onHome={() => navigation.navigate("Home")}
      onTrips={() => navigation.navigate("Trips")}
      onStart={() => navigation.navigate("Start")}
      onContacts={() => navigation.navigate("Contacts")}
      onProfile={() => navigation.navigate("Profile")}
    />
  );
}

function sessionFrom(payload) {
  if (!payload) return null;
  if (payload.session && payload.session.id) return payload.session;
  if (payload.id) return payload;
  return null;
}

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
      <View style={{ flex: 1, justifyContent: "center" }}>
        <View style={{ width: "100%", maxWidth: 520, alignSelf: "center", gap: 12 }}>
          <Brand />
          <View style={{ marginTop: 28, marginBottom: 8, gap: 10 }}>
            <Title>Your trip, monitored on your terms.</Title>
            <Muted>Start a safety session, keep the route, and get a check-in when the trip changes.</Muted>
          </View>
          <Field value={username} onChangeText={setUsername} placeholder="Username" />
          <Field value={password} onChangeText={setPassword} placeholder="Password" secureTextEntry />
          <ErrorLine error={error} />
          <Button label="Sign in" disabled={busy} onPress={() => signIn({ username, password })} />
          <Button label="Use demo mode" ghost disabled={busy} onPress={() => signIn({ demo: true })} />
          <Pressable onPress={() => navigation.navigate("Register")}>
            <Text style={{ color: colors.ink, fontWeight: "700", textAlign: "center" }}>Create an account</Text>
          </Pressable>
          <Muted>Location stays off until you allow it for a session. Byway does not contact emergency services.</Muted>
        </View>
      </View>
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

export function HomeScreen({ navigation, account }) {
  return (
    <Screen footer={appTabs(navigation, "home")}>
      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ gap: 14, paddingBottom: 12 }} showsVerticalScrollIndicator={false}>
        <Brand />
        <Hello>Hi, {account.name}</Hello>
        <Headline>How can we keep you safe today?</Headline>
        <HeroCard
          title="Start a Safety Session"
          body="Walk, cycle, transit, or rideshare"
          onPress={() => navigation.navigate("Start")}
        />
        <QuietCard
          icon="pin"
          title="Take me somewhere safe"
          body="Open places near you"
          onPress={() => navigation.navigate("Safe")}
        />
        <QuietCard
          icon="people"
          title="Group Mode"
          body="Stay together and look out for each other"
          onPress={() => navigation.navigate("Group")}
        />
        <QuietCard
          icon="doc"
          title="My Trips & Incidents"
          body="View past sessions and reports"
          onPress={() => navigation.navigate("Trips")}
        />
        {account.active_session ? (
          <Button label="Continue the open trip" onPress={() => navigation.navigate("Live", { sessionId: account.active_session })} />
        ) : null}
      </ScrollView>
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
  return <ChoiceGrid options={options} value={value} onChange={onChange} />;
}

export function StartScreen({ navigation }) {
  const [tripType, setTripType] = useState("walk");
  const [monitoring, setMonitoring] = useState("balanced");
  const [destination, setDestination] = useState("");
  const [places, setPlaces] = useState([]);
  const [chosen, setChosen] = useState(null);
  const [contacts, setContacts] = useState([]);
  const [share, setShare] = useState([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api("/api/contacts/")
      .then((data) => setContacts(data.contacts || []))
      .catch(() => setContacts([]));
  }, []);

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
          share_with: share,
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
        <Title>Start Safety Session</Title>
        <Muted>Trip type</Muted>
        <ChoiceRow options={TYPES} value={tripType} onChange={setTripType} />
        <Field value={destination} onChangeText={setDestination} placeholder="Where are you going?" />
        <Button label="Find places" ghost disabled={busy} onPress={findPlaces} />
        <Muted>Find places to choose a match near campus. Add a city, such as Chicago, Illinois, for somewhere farther away.</Muted>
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
        <Muted>Share with</Muted>
        {contacts.length ? (
          contacts.map((contact) => (
            <Button
              key={contact.id}
              label={`${share.includes(contact.id) ? "Selected · " : ""}${contact.name}${contact.preferred ? " · Preferred" : ""}`}
              ghost={!share.includes(contact.id)}
              onPress={() =>
                setShare((current) =>
                  current.includes(contact.id) ? current.filter((id) => id !== contact.id) : [...current, contact.id]
                )
              }
            />
          ))
        ) : (
          <Muted>No contacts yet.</Muted>
        )}
        <Button label="Add a contact" ghost onPress={() => navigation.navigate("Contacts")} />
        <Muted>Monitoring</Muted>
        <Muted>Balanced is the recommended setting.</Muted>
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
  const [status, setStatus] = useState("Asking for your location.");
  const [tripType, setTripType] = useState("walk");
  const [contacts, setContacts] = useState([]);
  const [share, setShare] = useState([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api("/api/contacts/")
      .then((data) => {
        const people = data.contacts || [];
        setContacts(people);
        const preferred = people.find((person) => person.preferred);
        if (preferred) setShare([preferred.id]);
      })
      .catch(() => setContacts([]));
    search();
  }, []);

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
          trip_type: tripType,
          safe_trip: true,
          share_with: share,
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
      <ScrollView contentContainerStyle={{ gap: 12, paddingBottom: 24 }}>
        <Title>Somewhere safe</Title>
        <Muted>
          Share your location to see open places near you. Closer places rank higher. This is not a crime score or a guarantee. If you are in danger, call 911.
        </Muted>
        <Muted>{status}</Muted>
        <Muted>
          Somewhere safe shares your location with your preferred contact from the start. A phone text is not sent. Two missed check-ins message that contact and open Unsafe Mode.
        </Muted>
        <ErrorLine error={error} />
        {!places.length ? <Button label="Allow location sharing" disabled={busy} onPress={search} /> : null}
        {places.map((place) => (
          <Card
            key={`${place.name}-${place.latitude}`}
            title={place.name}
            body={place.label || ""}
            onPress={() => go(place)}
          />
        ))}
        <Muted>How you will get there</Muted>
        <ChoiceRow options={TYPES} value={tripType} onChange={setTripType} />
        <Muted>Share with</Muted>
        {contacts.map((contact) => (
          <Button
            key={contact.id}
            label={`${share.includes(contact.id) ? "Selected · " : ""}${contact.name}${contact.preferred ? " · Preferred" : ""}`}
            ghost={!share.includes(contact.id)}
            onPress={() =>
              setShare((current) =>
                current.includes(contact.id) ? current.filter((id) => id !== contact.id) : [...current, contact.id]
              )
            }
          />
        ))}
      </ScrollView>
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
    if (next.unsafe_active || next.trip_type === "unsafe") setUnsafe(true);
    return next;
  }

  useEffect(() => {
    let watch;
    let timer;
    let stopped = false;
    (async () => {
      try {
        const current = await refresh();
        if (stopped || !current || current.status !== "active") return;
        const permission = await Location.requestForegroundPermissionsAsync();
        if (!permission.granted || stopped) return;
        watch = await Location.watchPositionAsync(
          { accuracy: Location.Accuracy.High, timeInterval: 20000, distanceInterval: 15 },
          async (position) => {
            if (position.coords.accuracy > 100) return;
            try {
              const next = sessionFrom(
                await api(`/api/sessions/${sessionId}/location/`, {
                  method: "POST",
                  body: {
                    latitude: position.coords.latitude,
                    longitude: position.coords.longitude,
                    accuracy: position.coords.accuracy,
                  },
                })
              );
              if (!stopped && next) {
                setSession(next);
                if (next.unsafe_active || next.trip_type === "unsafe") setUnsafe(true);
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
    const next = sessionFrom(await api(`/api/sessions/${sessionId}/answer/`, { method: "POST", body: { choice } }));
    if (!next) return;
    setSession(next);
    if (next.trip_type === "unsafe" || next.unsafe_active) setUnsafe(true);
    if (choice === "places") navigation.navigate("Safe");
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
        <Title>
          {session.trip_type === "unsafe"
            ? "Unsafe Mode"
            : session.status !== "active"
              ? "Session ended"
              : session.checkin
                ? "Check-in"
                : "Your Trip Is Active"}
        </Title>
        <Muted>
          {session.trip_type === "unsafe"
            ? "This was not a planned trip."
            : `${session.trip_label} to ${session.destination}`}
        </Muted>
        <TripMap
          route={session.route}
          path={session.path}
          you={
            session.latitude != null
              ? { latitude: session.latitude, longitude: session.longitude }
              : null
          }
          destination={
            session.trip_type !== "unsafe" && session.destination_latitude != null
              ? {
                  latitude: session.destination_latitude,
                  longitude: session.destination_longitude,
                  title: session.destination,
                }
              : null
          }
          color={session.trip_type === "unsafe" || session.unsafe_active ? "#9b3048" : "#1b5e52"}
        />
        <Muted>
          {session.status !== "active"
            ? "This session has ended. Location updates have stopped."
            : "Location is used only while this screen is open."}
        </Muted>
        {session.status !== "active" ? (
          <View style={{ gap: 8 }}>
            <Title>AI summary</Title>
            <Muted>
              {session.ai_summary ||
                "Written when this trip ends. It covers check-ins, what looked unusual, and any recording."}
            </Muted>
            <Muted>Saved in Byway for you to review. It is not sent to a contact. A phone text is not sent.</Muted>
          </View>
        ) : null}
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
        {session.steps && session.steps.length ? (
          <View style={{ gap: 6 }}>
            <Title>Directions</Title>
            {session.steps.slice(0, 6).map((step) => (
              <Muted key={step.text}>
                {step.text}
                {step.distance ? ` · ${step.distance}` : ""}
              </Muted>
            ))}
          </View>
        ) : null}
        <ErrorLine error={error} />
        {session.checkin && session.trip_type !== "unsafe" ? (
          <View style={{ gap: 8 }}>
            <Title>Check-in</Title>
            {session.checkin.choices.map((choice) => (
              <Button key={choice.id} label={choice.label} ghost={choice.id !== "ok"} onPress={() => answer(choice.id)} />
            ))}
          </View>
        ) : null}
        {unsafe && session.status === "active" ? (
          <View style={{ gap: 8 }}>
            <Muted>Unsafe Mode is on. This phone build does not record audio. A phone text is not sent.</Muted>
            <Button
              label="End Unsafe Mode"
              onPress={async () => {
                const next = sessionFrom(
                  await api(`/api/sessions/${sessionId}/unsafe-end/`, { method: "POST", body: {} })
                );
                if (next) {
                  setSession(next);
                  setUnsafe(next.unsafe_active || next.trip_type === "unsafe");
                }
              }}
            />
          </View>
        ) : null}
        {session.status === "active" && session.trip_type !== "unsafe" ? (
          <Button label="End session" ghost onPress={end} />
        ) : null}
        {session.status === "active" && session.trip_type === "unsafe" ? (
          <Button label="End Unsafe Mode" onPress={end} />
        ) : null}
      </ScrollView>
    </Screen>
  );
}

export function ContactsScreen({ navigation }) {
  const [contacts, setContacts] = useState([]);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [error, setError] = useState("");

  async function load() {
    const data = await api("/api/contacts/");
    setContacts(data.contacts || []);
  }

  useEffect(() => {
    const unsubscribe = navigation.addListener("focus", () => {
      load().catch((err) => setError(err.message));
    });
    return unsubscribe;
  }, [navigation]);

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

  async function remove(contact) {
    setError("");
    try {
      const data = await api(`/api/contacts/${contact.id}/`, { method: "POST", body: { delete: true } });
      setContacts(data.contacts || []);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <Screen footer={appTabs(navigation, "contacts")}>
      <ScrollView contentContainerStyle={{ gap: 12, paddingBottom: 24 }} showsVerticalScrollIndicator={false}>
        <Title>Contacts</Title>
        <Muted>People you add here can be chosen in Share with.</Muted>
        <Field value={name} onChangeText={setName} placeholder="Name" />
        <Field value={phone} onChangeText={setPhone} placeholder="Phone" />
        <ErrorLine error={error} />
        <Button label="Add contact" onPress={add} />
        {contacts.length ? (
          contacts.map((contact) => (
            <View key={contact.id} style={{ gap: 8 }}>
              <Card
                title={contact.name}
                body={contact.preferred ? "Preferred" : contact.custom_rules ? "Custom rules" : "Common rules"}
                onPress={() => navigation.navigate("ContactEdit", { contact })}
              />
              <View style={{ flexDirection: "row", gap: 8 }}>
                <View style={{ flex: 1 }}>
                  <Button
                    label="Edit"
                    ghost
                    onPress={() => navigation.navigate("ContactEdit", { contact })}
                  />
                </View>
                <View style={{ flex: 1 }}>
                  <Button label="Remove" ghost onPress={() => remove(contact)} />
                </View>
              </View>
            </View>
          ))
        ) : (
          <Muted>No contacts yet.</Muted>
        )}
      </ScrollView>
    </Screen>
  );
}

const RULES = [
  ["checkin", "Open another check-in"],
  ["location", "Share live location"],
  ["alert", "Send an alert"],
];

export function ContactEditScreen({ navigation, route }) {
  const initial = route.params.contact;
  const [name, setName] = useState(initial.name);
  const [phone, setPhone] = useState(initial.phone);
  const [custom, setCustom] = useState(!!initial.custom_rules);
  const [rules, setRules] = useState(initial.rules || []);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);

  function toggle(rule) {
    setRules((current) => (current.includes(rule) ? current.filter((item) => item !== rule) : [...current, rule]));
  }

  async function save() {
    setError("");
    setSaved(false);
    try {
      await api(`/api/contacts/${initial.id}/`, {
        method: "POST",
        body: { name, phone, custom_rules: custom, rules },
      });
      setSaved(true);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <Screen>
      <ScrollView contentContainerStyle={{ gap: 12, paddingBottom: 24 }}>
        <Title>Edit {name || "contact"}</Title>
        <Field value={name} onChangeText={setName} placeholder="Name" />
        <Field value={phone} onChangeText={setPhone} placeholder="Phone" />
        <Muted>Rules for this person</Muted>
        <MonitorRow
          options={[
            ["common", "Same as everyone"],
            ["custom", "Custom"],
          ]}
          value={custom ? "custom" : "common"}
          onChange={(mode) => setCustom(mode === "custom")}
        />
        {custom ? (
          <>
            <Muted>If a check-in is missed</Muted>
            {RULES.map(([id, label]) => (
              <Button key={id} label={label} ghost={!rules.includes(id)} onPress={() => toggle(id)} />
            ))}
          </>
        ) : null}
        {saved ? <Muted>Saved for {name}.</Muted> : null}
        <ErrorLine error={error} />
        <Button label="Save" onPress={save} />
        <Button label="Back" ghost onPress={() => navigation.goBack()} />
      </ScrollView>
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
        <Title>Invite your group</Title>
        <Muted>Invite cards are your contacts. Add a name and phone for anyone else. A phone text is not sent.</Muted>
        {group && group.ready ? (
        <TripMap
          markers={(group && group.members ? group.members : [])
            .map((member, index) => {
              const spot = GROUP_SPOTS[member.detail];
              if (!spot) return null;
              return {
                id: `${member.name}-${index}`,
                title: member.name,
                latitude: spot.latitude,
                longitude: spot.longitude,
                color: ["#1b5e52", "#3d5a80", "#8a6a4f"][index % 3],
              };
            })
            .filter(Boolean)}
        />
        ) : null}
        <Muted>{group && group.ready ? "Each person is placed at a ready spot. These are not live locations. A phone text is not sent." : "Invite someone to open the outing."}</Muted>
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
        ) : null}
      </ScrollView>
    </Screen>
  );
}

export function TripsScreen({ navigation }) {
  const [filter, setFilter] = useState("all");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let stopped = false;
    setError("");
    api(`/api/trips/?status=${filter}`)
      .then((next) => {
        if (!stopped) setData(next);
      })
      .catch((err) => {
        if (!stopped) setError(err.message);
      });
    return () => {
      stopped = true;
    };
  }, [filter]);

  const rows = [...((data && data.unsafe) || []), ...((data && data.trips) || [])];

  return (
    <Screen footer={appTabs(navigation, "trips")}>
      <Title>My Trips</Title>
      <Muted>
        {data ? `${data.total} saved · ${data.pinged} pinged` : "Saved sessions"}
      </Muted>
      <View style={{ flexDirection: "row", gap: 8 }}>
        {[
          ["all", "All"],
          ["active", "Active"],
          ["pinged", "Pinged"],
        ].map(([id, label]) => (
          <Pressable key={id} onPress={() => setFilter(id)} style={{ paddingVertical: 8, paddingHorizontal: 4 }}>
            <Text style={{ color: filter === id ? colors.coral : colors.muted, fontWeight: "700" }}>{label}</Text>
          </Pressable>
        ))}
      </View>
      <ErrorLine error={error} />
      <FlatList
        data={rows}
        keyExtractor={(item) => `${item.unsafe_mode ? "u" : "t"}-${item.id}`}
        contentContainerStyle={{ gap: 12, paddingBottom: 24 }}
        renderItem={({ item }) => (
          <Card
            title={`${item.when} · ${item.trip_label}`}
            body={`${item.state} · ${item.destination}`}
            onPress={() => navigation.navigate("Live", { sessionId: item.id })}
          />
        )}
      />
    </Screen>
  );
}

export function ProfileScreen({ navigation, onSignedOut }) {
  const [profile, setProfile] = useState({
    name: "",
    username: "",
    monitoring: "balanced",
    audio: "7",
    location: "30",
    escalation: "contacts",
  });
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    api("/api/profile/")
      .then((next) => setProfile((current) => ({ ...current, ...next })))
      .catch((err) => setError(err.message));
  }, []);

  function choose(key, value) {
    setSaved(false);
    setProfile((current) => ({ ...current, [key]: value }));
  }

  async function save() {
    setSaved(false);
    setError("");
    try {
      setProfile(await api("/api/profile/", { method: "POST", body: profile }));
      setSaved(true);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <Screen footer={appTabs(navigation, "profile")}>
      <ScrollView contentContainerStyle={{ gap: 14, paddingBottom: 24 }} showsVerticalScrollIndicator={false}>
        <Title>Profile</Title>
        {profile.name ? <Text style={{ color: colors.ink, fontSize: 22, fontWeight: "700" }}>{profile.name}</Text> : null}
        {profile.username ? <Muted>Signed in as {profile.username}.</Muted> : null}
        <Title>Preferences</Title>
        <Muted>Monitoring sensitivity</Muted>
        <MonitorRow
          options={[
            ["cautious", "Cautious"],
            ["balanced", "Balanced"],
            ["calm", "Calm"],
          ]}
          value={profile.monitoring}
          onChange={(monitoring) => choose("monitoring", monitoring)}
        />
        <Muted>Audio retention</Muted>
        <MonitorRow
          options={[
            ["1", "1 day"],
            ["7", "7 days"],
            ["keep", "Until I delete"],
          ]}
          value={profile.audio}
          onChange={(audio) => choose("audio", audio)}
        />
        <Muted>Location retention</Muted>
        <MonitorRow
          options={[
            ["7", "7 days"],
            ["30", "30 days"],
            ["keep", "Until I delete"],
          ]}
          value={profile.location}
          onChange={(location) => choose("location", location)}
        />
        <Muted>Auto escalation</Muted>
        <MonitorRow
          options={[
            ["contacts", "Contacts only"],
            ["ask", "Ask me"],
            ["off", "Off"],
          ]}
          value={profile.escalation}
          onChange={(escalation) => choose("escalation", escalation)}
        />
        {saved ? <Muted>Preferences saved for this account.</Muted> : null}
        <ErrorLine error={error} />
        <Button label="Save preferences" onPress={save} />
        <Button
          label="Log out"
          ghost
          onPress={async () => {
            await setToken(null);
            onSignedOut();
          }}
        />
      </ScrollView>
    </Screen>
  );
}
