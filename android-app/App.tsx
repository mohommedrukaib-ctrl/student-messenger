import React, { useEffect, useRef, useState } from 'react';
import {
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
  NativeModules,
  NativeEventEmitter,
  PermissionsAndroid,
  Platform,
} from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';

const { SmsModule } = NativeModules;

type ServerMode = 'wifi' | 'usb' | 'remote';

interface SimCard {
  slotIndex: number;
  subscriptionId: number;
  carrierName: string;
  number?: string;
}

const sleep = (ms: number) => new Promise(res => setTimeout(res, ms));

export default function App() {
  const [serverMode, setServerMode] = useState<ServerMode>('wifi');
  const [wifiUrl, setWifiUrl] = useState('http://192.168.1.80:8000');
  const [usbUrl] = useState('http://127.0.0.1:8000');
  const [remoteUrl, setRemoteUrl] = useState('https://your-tunnel.trycloudflare.com');

  const [deviceName, setDeviceName] = useState('My Android SMS Phone');
  const [pairingSecret, setPairingSecret] = useState('SM-2025');
  const [deviceToken, setDeviceToken] = useState('');
  const [selectedSim, setSelectedSim] = useState(1);
  const [simCards, setSimCards] = useState<SimCard[]>([]);
  const [permissionsGranted, setPermissionsGranted] = useState(false);
  const [isRunning, setIsRunning] = useState(false);
  const [logs, setLogs] = useState<string[]>([]);

  const isRunningRef = useRef(false);
  const activeUrl =
    serverMode === 'wifi' ? wifiUrl : serverMode === 'usb' ? usbUrl : remoteUrl;

  const appendLog = (msg: string) => {
    const time = new Date().toLocaleTimeString();
    setLogs(prev => [`[${time}] ${msg}`, ...prev.slice(0, 79)]);
  };

  useEffect(() => {
    (async () => {
      const savedToken = await AsyncStorage.getItem('device_token');
      const savedWifi = await AsyncStorage.getItem('wifi_url');
      const savedRemote = await AsyncStorage.getItem('remote_url');
      if (savedToken) setDeviceToken(savedToken);
      if (savedWifi) setWifiUrl(savedWifi);
      if (savedRemote) setRemoteUrl(savedRemote);
      await requestSmsPermissions();
    })();

    const emitter = new NativeEventEmitter(SmsModule);
    const sub = emitter.addListener('onSmsDelivered', async (event: { jobId: string }) => {
      appendLog(`[Delivered] Confirmed delivery for job ${event.jobId.slice(0, 8)}`);
      if (deviceToken) {
        try {
          await fetch(`${activeUrl}/api/device/jobs/${event.jobId}/result`, {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              Authorization: `Bearer ${deviceToken}`,
            },
            body: JSON.stringify({ status: 'delivered', error_message: '' }),
          });
        } catch {}
      }
    });

    return () => sub.remove();
  }, [deviceToken, activeUrl]);

  const requestSmsPermissions = async () => {
    if (Platform.OS !== 'android') return;
    try {
      const perms = [
        PermissionsAndroid.PERMISSIONS.SEND_SMS,
        PermissionsAndroid.PERMISSIONS.READ_PHONE_STATE,
      ];
      if (Platform.Version >= 33) {
        perms.push(PermissionsAndroid.PERMISSIONS.POST_NOTIFICATIONS);
      }
      const res = await PermissionsAndroid.requestMultiple(perms);
      const granted =
        res[PermissionsAndroid.PERMISSIONS.SEND_SMS] ===
          PermissionsAndroid.RESULTS.GRANTED &&
        res[PermissionsAndroid.PERMISSIONS.READ_PHONE_STATE] ===
          PermissionsAndroid.RESULTS.GRANTED;
      setPermissionsGranted(granted);

      if (granted) {
        const sims = await SmsModule.getSimCards();
        setSimCards(sims || []);
        appendLog(`Detected ${sims?.length || 0} active SIM card(s).`);
      } else {
        appendLog('[!] SEND_SMS or READ_PHONE_STATE permission denied.');
      }
    } catch (e: any) {
      appendLog(`Permission error: ${e.message}`);
    }
  };

  const pairDeviceWithServer = async () => {
    try {
      await AsyncStorage.setItem('wifi_url', wifiUrl);
      await AsyncStorage.setItem('remote_url', remoteUrl);

      const response = await fetch(`${activeUrl}/api/device/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: deviceName,
          android_version: String(Platform.Version),
          pairing_secret: pairingSecret,
          existing_token: deviceToken || null,
          sim_cards: simCards,
        }),
      });

      if (!response.ok) {
        const errText = await response.text();
        appendLog(`[Error] Pairing Failed (${response.status}): ${errText}`);
        return;
      }

      const data = await response.json();
      setDeviceToken(data.device_token);
      setSelectedSim(data.selected_sim_slot || 1);
      await AsyncStorage.setItem('device_token', data.device_token);
      appendLog(`[OK] Paired with ${activeUrl} as "${data.name}"!`);
    } catch (e: any) {
      appendLog(`[Connection Error] Cannot reach ${activeUrl}: ${e.message}`);
    }
  };

  const toggleSenderEngine = async () => {
    if (isRunningRef.current) {
      isRunningRef.current = false;
      setIsRunning(false);
      await SmsModule.stopForegroundEngine();
      appendLog('[Stopped] SMS Sender Engine stopped.');
      return;
    }

    if (!deviceToken) {
      appendLog('[!] Please tap "1-Tap Pair Device" first.');
      return;
    }

    isRunningRef.current = true;
    setIsRunning(true);
    await SmsModule.startForegroundEngine();
    appendLog(`[Started] Engine listening on ${activeUrl} (SIM ${selectedSim})`);
    runPollingLoop();
  };

  const runPollingLoop = async () => {
    while (isRunningRef.current) {
      try {
        const claimRes = await fetch(`${activeUrl}/api/device/jobs/claim`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${deviceToken}`,
          },
          body: JSON.stringify({ batch_size: 2, sim_slot: selectedSim }),
        });

        if (claimRes.ok) {
          const { jobs } = await claimRes.json();
          if (jobs && jobs.length > 0) {
            appendLog(`Claimed ${jobs.length} SMS job(s).`);
            for (const job of jobs) {
              if (!isRunningRef.current) break;

              const sendResult = await SmsModule.sendSms(
                job.phone_number,
                job.message,
                job.sim_slot || selectedSim,
                job.job_id,
              );

              await fetch(`${activeUrl}/api/device/jobs/${job.job_id}/result`, {
                method: 'POST',
                headers: {
                  'Content-Type': 'application/json',
                  Authorization: `Bearer ${deviceToken}`,
                },
                body: JSON.stringify({
                  status: sendResult.status === 'submitted' ? 'delivered' : 'failed',
                  error_message: sendResult.error || '',
                }),
              });

              appendLog(
                `${sendResult.status === 'submitted' ? '[Sent]' : '[Failed]'} -> ${
                  job.student_name
                } (${job.phone_number}) [SIM ${job.sim_slot || selectedSim}]`,
              );

              await sleep(job.send_delay_ms || 1500);
            }
          }
        }
      } catch (err: any) {
        appendLog(`Poll warning: ${err.message}`);
      }
      await sleep(1500);
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>Student Messenger Gateway</Text>
        <Text style={styles.subtitle}>Direct Android SIM Sender | Local & Cloud Ready</Text>

        <View style={styles.card}>
          <Text style={styles.sectionTitle}>1. Server Connection Mode</Text>
          <View style={styles.row}>
            {(['wifi', 'usb', 'remote'] as ServerMode[]).map(mode => (
              <TouchableOpacity
                key={mode}
                onPress={() => setServerMode(mode)}
                style={[styles.tabBtn, serverMode === mode && styles.tabBtnActive]}>
                <Text style={styles.tabText}>
                  {mode === 'wifi' ? 'Local Wi-Fi' : mode === 'usb' ? 'USB Cable' : 'Remote URL'}
                </Text>
              </TouchableOpacity>
            ))}
          </View>

          {serverMode === 'wifi' && (
            <TextInput
              style={styles.input}
              value={wifiUrl}
              onChangeText={setWifiUrl}
              placeholder="http://192.168.1.80:8000"
              placeholderTextColor="#64748b"
            />
          )}
          {serverMode === 'usb' && (
            <Text style={styles.helperText}>
              Using USB ADB Reverse: {usbUrl} (Run `adb reverse tcp:8000 tcp:8000` on PC)
            </Text>
          )}
          {serverMode === 'remote' && (
            <TextInput
              style={styles.input}
              value={remoteUrl}
              onChangeText={setRemoteUrl}
              placeholder="https://your-app.trycloudflare.com"
              placeholderTextColor="#64748b"
            />
          )}

          <View style={styles.row}>
            <TextInput
              style={[styles.input, { flex: 1, marginRight: 8 }]}
              value={deviceName}
              onChangeText={setDeviceName}
              placeholder="Phone Name"
              placeholderTextColor="#64748b"
            />
            <TextInput
              style={[styles.input, { width: 110 }]}
              value={pairingSecret}
              onChangeText={setPairingSecret}
              placeholder="Secret"
              placeholderTextColor="#64748b"
            />
          </View>

          <TouchableOpacity style={styles.pairBtn} onPress={pairDeviceWithServer}>
            <Text style={styles.pairBtnText}>
              {deviceToken ? '[Sync] Re-Sync / Switch Server' : '[Pair] 1-Tap Pair Device'}
            </Text>
          </TouchableOpacity>
        </View>

        <View style={styles.card}>
          <Text style={styles.sectionTitle}>2. SIM Slot & Permissions</Text>
          <View style={styles.row}>
            <TouchableOpacity
              onPress={() => setSelectedSim(1)}
              style={[styles.simBtn, selectedSim === 1 && styles.simBtnActive]}>
              <Text style={styles.tabText}>
                SIM 1 {simCards[0] ? `(${simCards[0].carrierName})` : ''}
              </Text>
            </TouchableOpacity>
            <TouchableOpacity
              onPress={() => setSelectedSim(2)}
              style={[styles.simBtn, selectedSim === 2 && styles.simBtnActive]}>
              <Text style={styles.tabText}>
                SIM 2 {simCards[1] ? `(${simCards[1].carrierName})` : ''}
              </Text>
            </TouchableOpacity>
          </View>

          {!permissionsGranted && (
            <TouchableOpacity style={styles.permBtn} onPress={requestSmsPermissions}>
              <Text style={styles.pairBtnText}>Grant SMS & SIM Permissions</Text>
            </TouchableOpacity>
          )}
        </View>

        <TouchableOpacity
          onPress={toggleSenderEngine}
          style={[styles.engineBtn, isRunning ? styles.engineStop : styles.engineStart]}>
          <Text style={styles.engineBtnText}>
            {isRunning ? '||  STOP SENDER ENGINE' : '>  START SENDER ENGINE'}
          </Text>
        </TouchableOpacity>

        <View style={styles.card}>
          <Text style={styles.sectionTitle}>Live Activity Log</Text>
          {logs.map((log, i) => (
            <Text key={i} style={styles.logLine}>
              {log}
            </Text>
          ))}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#020617' },
  content: { padding: 16 },
  title: { fontSize: 20, fontWeight: '700', color: '#f8fafc' },
  subtitle: { fontSize: 12, color: '#10b981', marginBottom: 16 },
  card: {
    backgroundColor: '#0f172a',
    borderColor: '#1e293b',
    borderWidth: 1,
    borderRadius: 12,
    padding: 14,
    marginBottom: 14,
  },
  sectionTitle: { fontSize: 14, fontWeight: '700', color: '#e2e8f0', marginBottom: 10 },
  row: { flexDirection: 'row', alignItems: 'center', marginBottom: 10 },
  tabBtn: {
    flex: 1,
    paddingVertical: 8,
    backgroundColor: '#1e293b',
    borderRadius: 8,
    marginRight: 6,
    alignItems: 'center',
  },
  tabBtnActive: { backgroundColor: '#059669' },
  tabText: { color: '#f8fafc', fontSize: 12, fontWeight: '600' },
  input: {
    backgroundColor: '#020617',
    borderColor: '#334155',
    borderWidth: 1,
    borderRadius: 8,
    color: '#f8fafc',
    paddingHorizontal: 12,
    paddingVertical: 8,
    fontSize: 13,
    marginBottom: 10,
  },
  helperText: { color: '#94a3b8', fontSize: 12, marginBottom: 10 },
  pairBtn: {
    backgroundColor: '#3b82f6',
    paddingVertical: 11,
    borderRadius: 8,
    alignItems: 'center',
  },
  pairBtnText: { color: '#ffffff', fontWeight: '700', fontSize: 13 },
  simBtn: {
    flex: 1,
    paddingVertical: 10,
    backgroundColor: '#1e293b',
    borderRadius: 8,
    marginRight: 6,
    alignItems: 'center',
  },
  simBtnActive: { backgroundColor: '#10b981' },
  permBtn: {
    backgroundColor: '#f59e0b',
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: 'center',
  },
  engineBtn: {
    paddingVertical: 16,
    borderRadius: 12,
    alignItems: 'center',
    marginBottom: 14,
  },
  engineStart: { backgroundColor: '#10b981' },
  engineStop: { backgroundColor: '#ef4444' },
  engineBtnText: { color: '#020617', fontWeight: '900', fontSize: 15 },
  logLine: { color: '#94a3b8', fontSize: 11, fontFamily: 'monospace', marginBottom: 4 },
});