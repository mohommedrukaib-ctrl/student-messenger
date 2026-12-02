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
  StatusBar,
  LogBox,
} from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';

LogBox.ignoreLogs(['`new NativeEventEmitter()`']);

const { SmsModule } = NativeModules;

type ServerMode = 'wifi' | 'usb' | 'remote';

interface SimCard {
  slotIndex: number;
  subscriptionId: number;
  carrierName: string;
  number?: string;
}

interface ClaimedJob {
  job_id: string;
  phone_number: string;
  student_name: string;
  message: string;
  sim_slot: number;
  carrier?: string;
  send_delay_ms: number;
}

const sleep = (ms: number) => new Promise(res => setTimeout(res, ms));

const sanitizeUrl = (url: string): string => {
  return url.trim().replace(/\/+$/, '');
};

const getAutoDetectedPhoneName = (): string => {
  const brand = (Platform.constants as any)?.Brand || (Platform.constants as any)?.Manufacturer || '';
  const model = (Platform.constants as any)?.Model || '';
  const fullName = `${brand} ${model}`.trim();
  return fullName.length > 0 ? fullName : 'Android Phone';
};

export default function App() {
  const [serverMode, setServerMode] = useState<ServerMode>('wifi');
  const [wifiUrl, setWifiUrl] = useState('http://192.168.1.80:8000');
  const [usbUrl] = useState('http://127.0.0.1:8000');
  const [remoteUrl, setRemoteUrl] = useState('https://your-tunnel.trycloudflare.com');

  const [deviceName, setDeviceName] = useState(getAutoDetectedPhoneName());
  const [pairingSecret, setPairingSecret] = useState('SM-2025');
  const [deviceToken, setDeviceToken] = useState('');
  const [selectedSim, setSelectedSim] = useState(1);
  const [simCards, setSimCards] = useState<SimCard[]>([]);
  const [permissionsGranted, setPermissionsGranted] = useState(false);
  const [isRunning, setIsRunning] = useState(false);
  const [logs, setLogs] = useState<string[]>([]);

  // Telemetry
  const [batteryPct, setBatteryPct] = useState(100);
  const [batteryTemp, setBatteryTemp] = useState(25.0);
  const [isCharging, setIsCharging] = useState(false);

  // Anti-SIM-Ban Quotas
  const [sentThisHour, setSentThisHour] = useState(0);
  const [hourlyCap, setHourlyCap] = useState(150);
  const [sentToday, setSentToday] = useState(0);

  // AMOLED Power Saver Mode
  const [isOledMode, setIsOledMode] = useState(false);

  // Active URL with trailing slashes sanitized
  const rawActiveUrl = serverMode === 'wifi' ? wifiUrl : serverMode === 'usb' ? usbUrl : remoteUrl;
  const activeUrl = sanitizeUrl(rawActiveUrl);

  // Synchronization refs for background tasks & event listeners
  const isRunningRef = useRef(false);
  const activeUrlRef = useRef(activeUrl);
  const deviceTokenRef = useRef(deviceToken);
  const selectedSimRef = useRef(selectedSim);

  useEffect(() => {
    activeUrlRef.current = activeUrl;
  }, [activeUrl]);

  useEffect(() => {
    deviceTokenRef.current = deviceToken;
  }, [deviceToken]);

  useEffect(() => {
    selectedSimRef.current = selectedSim;
  }, [selectedSim]);

  const appendLog = (msg: string) => {
    const time = new Date().toLocaleTimeString();
    setLogs(prev => [`[${time}] ${msg}`, ...prev.slice(0, 79)]);
  };

  // Hourly quota reset
  useEffect(() => {
    const timer = setInterval(() => {
      setSentThisHour(0);
      appendLog('⏰ Anti-Ban: Hourly counter reset to 0.');
    }, 3600000);
    return () => clearInterval(timer);
  }, []);

  // Periodic Telemetry Heartbeat (every 10s)
  useEffect(() => {
    const hbInterval = setInterval(async () => {
      if (SmsModule) {
        try {
          const telemetry = await SmsModule.getBatteryTelemetry();
          setBatteryPct(telemetry.batteryLevel);
          setBatteryTemp(telemetry.batteryTemp);
          setIsCharging(telemetry.isCharging);

          const currentToken = deviceTokenRef.current;
          const currentUrl = activeUrlRef.current;

          if (currentToken && currentUrl) {
            await fetch(`${currentUrl}/api/device/heartbeat`, {
              method: 'POST',
              headers: {
                'Content-Type': 'application/json',
                Authorization: `Bearer ${currentToken}`,
              },
              body: JSON.stringify({
                battery_level: telemetry.batteryLevel,
                battery_temp: telemetry.batteryTemp,
                is_charging: telemetry.isCharging,
              }),
            });
          }
        } catch {}
      }
    }, 10000);
    return () => clearInterval(hbInterval);
  }, []);

  // 1. Initial configuration load: Runs ONLY ONCE on mount
  useEffect(() => {
    (async () => {
      try {
        const savedToken = await AsyncStorage.getItem('device_token');
        const savedWifi = await AsyncStorage.getItem('wifi_url');
        const savedRemote = await AsyncStorage.getItem('remote_url');
        const savedMode = await AsyncStorage.getItem('server_mode');
        const savedName = await AsyncStorage.getItem('device_custom_name');

        if (savedToken) setDeviceToken(savedToken);
        if (savedWifi) setWifiUrl(savedWifi);
        if (savedRemote) setRemoteUrl(savedRemote);
        if (savedMode && (savedMode === 'wifi' || savedMode === 'usb' || savedMode === 'remote')) {
          setServerMode(savedMode as ServerMode);
        }
        if (savedName) setDeviceName(savedName);
      } catch (err) {
        console.warn('Storage restore error:', err);
      }

      await requestSmsPermissions();
    })();
  }, []);

  // 2. Native SMS Event Listeners: Registered ONCE with persistent refs
  useEffect(() => {
    if (!SmsModule) return;

    const emitter = new NativeEventEmitter(SmsModule);

    // Listener 1: Delivery Confirmation
    const subDelivery = emitter.addListener('onSmsDelivered', async (event: { jobId: string }) => {
      appendLog(`[Delivered] GSM tower confirmed job ${event.jobId.slice(0, 8)}`);
      const currentToken = deviceTokenRef.current;
      const currentUrl = activeUrlRef.current;
      if (currentToken && currentUrl) {
        try {
          await fetch(`${currentUrl}/api/device/jobs/${event.jobId}/result`, {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              Authorization: `Bearer ${currentToken}`,
            },
            body: JSON.stringify({ status: 'delivered', error_message: '' }),
          });
        } catch {}
      }
    });

    // Listener 2: Inbound SMS from Parent
    const subInbound = emitter.addListener(
      'onSmsReceived',
      async (event: { sender: string; message: string; timestamp: number }) => {
        appendLog(`[Incoming SMS] From ${event.sender}: "${event.message.slice(0, 30)}..."`);
        const currentToken = deviceTokenRef.current;
        const currentUrl = activeUrlRef.current;
        if (currentToken && currentUrl) {
          try {
            await fetch(`${currentUrl}/api/device/inbox/sync`, {
              method: 'POST',
              headers: {
                'Content-Type': 'application/json',
                Authorization: `Bearer ${currentToken}`,
              },
              body: JSON.stringify({
                sender: event.sender,
                message: event.message,
                timestamp: event.timestamp,
              }),
            });
          } catch {}
        }
      },
    );

    return () => {
      subDelivery.remove();
      subInbound.remove();
    };
  }, []);

  const handleWifiUrlChange = (text: string) => {
    setWifiUrl(text);
    AsyncStorage.setItem('wifi_url', text).catch(() => {});
  };

  const handleRemoteUrlChange = (text: string) => {
    setRemoteUrl(text);
    AsyncStorage.setItem('remote_url', text).catch(() => {});
  };

  const handleServerModeChange = (mode: ServerMode) => {
    setServerMode(mode);
    AsyncStorage.setItem('server_mode', mode).catch(() => {});
  };

  const handleDeviceNameChange = (name: string) => {
    setDeviceName(name);
    AsyncStorage.setItem('device_custom_name', name).catch(() => {});
  };

  const requestSmsPermissions = async () => {
    if (Platform.OS !== 'android') return;
    try {
      const perms = [
        PermissionsAndroid.PERMISSIONS.SEND_SMS,
        PermissionsAndroid.PERMISSIONS.RECEIVE_SMS,
        PermissionsAndroid.PERMISSIONS.READ_PHONE_STATE,
        PermissionsAndroid.PERMISSIONS.CALL_PHONE,
      ];
      if (Platform.Version >= 33) {
        perms.push(PermissionsAndroid.PERMISSIONS.POST_NOTIFICATIONS);
      }
      const res = await PermissionsAndroid.requestMultiple(perms);
      const granted =
        res[PermissionsAndroid.PERMISSIONS.SEND_SMS] === PermissionsAndroid.RESULTS.GRANTED &&
        res[PermissionsAndroid.PERMISSIONS.READ_PHONE_STATE] === PermissionsAndroid.RESULTS.GRANTED;
      setPermissionsGranted(granted);

      if (granted && SmsModule) {
        const sims = await SmsModule.getSimCards();
        setSimCards(sims || []);
        appendLog(
          `Detected ${sims?.length || 0} active SIM card(s): ${sims?.map((s: SimCard) => s.carrierName).join(', ')}`,
        );
      } else {
        appendLog('[!] Permission required for SEND_SMS and READ_PHONE_STATE.');
      }
    } catch (e: any) {
      appendLog(`Permission error: ${e.message}`);
    }
  };

  const pairDeviceWithServer = async () => {
    try {
      const targetUrl = activeUrlRef.current;
      await AsyncStorage.setItem('wifi_url', wifiUrl);
      await AsyncStorage.setItem('remote_url', remoteUrl);
      await AsyncStorage.setItem('server_mode', serverMode);
      await AsyncStorage.setItem('device_custom_name', deviceName);

      appendLog(`[Pairing] Connecting to ${targetUrl}...`);

      const response = await fetch(`${targetUrl}/api/device/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: deviceName.trim(),
          phone_model: getAutoDetectedPhoneName(),
          android_version: `Android ${Platform.Version}`,
          pairing_secret: pairingSecret.trim(),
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
      appendLog(`[OK] Paired with ${targetUrl} as "${data.name}"!`);
    } catch (e: any) {
      appendLog(`[Connection Error] Cannot reach server: ${e.message}`);
    }
  };

  const triggerUssd = async (code: string) => {
    if (SmsModule) {
      appendLog(`[USSD] Dialing ${code}...`);
      await SmsModule.dialUssdCode(code);
    }
  };

  const toggleSenderEngine = async () => {
    if (isRunningRef.current) {
      isRunningRef.current = false;
      setIsRunning(false);
      if (SmsModule) await SmsModule.stopForegroundEngine();
      appendLog('[Stopped] SMS Engine halted.');
      return;
    }

    if (!deviceToken) {
      appendLog('[!] Please tap "1-Tap Pair Device" first.');
      return;
    }

    isRunningRef.current = true;
    setIsRunning(true);
    if (SmsModule) await SmsModule.startForegroundEngine();
    appendLog(`[Started] Engine active on ${activeUrl} (Anti-Ban active)`);
    runPollingLoop();
  };

  const runPollingLoop = async () => {
    while (isRunningRef.current) {
      try {
        if (sentThisHour >= hourlyCap) {
          appendLog(`⚠️ Hourly limit (${hourlyCap}) reached. Pausing 60s for SIM safety...`);
          await sleep(60000);
          continue;
        }

        const currentUrl = activeUrlRef.current;
        const currentToken = deviceTokenRef.current;
        const currentSim = selectedSimRef.current;

        if (!currentToken || !currentUrl) {
          appendLog('⚠️ Missing device token or URL.');
          await sleep(3000);
          continue;
        }

        const claimRes = await fetch(`${currentUrl}/api/device/jobs/claim`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${currentToken}`,
          },
          body: JSON.stringify({ batch_size: 1, sim_slot: currentSim }),
        });

        if (claimRes.ok) {
          const { jobs }: { jobs: ClaimedJob[] } = await claimRes.json();
          if (jobs && jobs.length > 0) {
            for (const job of jobs) {
              if (!isRunningRef.current) break;

              const activeSim = currentSim;
              const activeSimInfo = simCards.find(s => s.slotIndex === activeSim);
              const carrierLabel = activeSimInfo ? activeSimInfo.carrierName : `SIM ${activeSim}`;

              appendLog(`[Dispatching via ${carrierLabel}] -> ${job.phone_number}...`);

              const sendResult = await SmsModule.sendSms(
                job.phone_number,
                job.message,
                activeSim,
                job.job_id,
              );

              const isSuccess = sendResult.status === 'submitted';

              await fetch(`${currentUrl}/api/device/jobs/${job.job_id}/result`, {
                method: 'POST',
                headers: {
                  'Content-Type': 'application/json',
                  Authorization: `Bearer ${currentToken}`,
                },
                body: JSON.stringify({
                  status: isSuccess ? 'delivered' : 'failed',
                  error_message: sendResult.error || '',
                }),
              });

              if (isSuccess) {
                setSentThisHour(h => h + 1);
                setSentToday(t => t + 1);
                appendLog(
                  `[Sent via ${carrierLabel}] -> ${job.student_name} (${job.phone_number})`,
                );
              } else {
                appendLog(`[Failed on ${carrierLabel}] -> ${job.phone_number}: ${sendResult.error || 'Radio error'}`);
              }

              const baseDelay = job.send_delay_ms || 2500;
              const jitter = Math.floor(Math.random() * 1600) - 800;
              await sleep(Math.max(1800, baseDelay + jitter));
            }
          }
        }
      } catch (err: any) {
        appendLog(`Poll warning: ${err.message}`);
      }
      await sleep(1500);
    }
  };

  if (isOledMode) {
    return (
      <TouchableOpacity
        activeOpacity={1}
        onPress={() => setIsOledMode(false)}
        style={styles.oledContainer}>
        <StatusBar hidden />
        <View style={styles.oledBox}>
          <Text style={styles.oledTitle}>⚡ AMOLED RUN MODE</Text>
          <Text style={styles.oledStat}>Engine: {isRunning ? 'DISPATCHING' : 'IDLE'}</Text>
          <Text style={styles.oledStat}>Model: {getAutoDetectedPhoneName()}</Text>
          <Text style={styles.oledStat}>Battery: {batteryPct}% ({batteryTemp}°C)</Text>
          <Text style={styles.oledStat}>Sent Today: {sentToday}</Text>
          <Text style={styles.oledStat}>
            This Hour: {sentThisHour} / {hourlyCap}
          </Text>
          <Text style={styles.oledSub}>Tap anywhere to wake screen</Text>
        </View>
      </TouchableOpacity>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <StatusBar barStyle="light-content" backgroundColor="#020617" />
      <ScrollView contentContainerStyle={styles.content}>
        <View style={styles.headerRow}>
          <View>
            <Text style={styles.title}>Student Messenger Gateway</Text>
            <Text style={styles.subtitle}>Direct Android SIM Sender | Sri Lanka</Text>
          </View>
          <TouchableOpacity onPress={() => setIsOledMode(true)} style={styles.oledBtn}>
            <Text style={styles.oledBtnText}>🌙 AMOLED</Text>
          </TouchableOpacity>
        </View>

        {/* Quota & Telemetry Counters */}
        <View style={styles.quotaRow}>
          <View style={styles.quotaBox}>
            <Text style={styles.quotaNum}>{sentToday}</Text>
            <Text style={styles.quotaLabel}>Sent Today</Text>
          </View>
          <View style={styles.quotaBox}>
            <Text style={styles.quotaNum}>
              {sentThisHour} / {hourlyCap}
            </Text>
            <Text style={styles.quotaLabel}>Hourly Quota</Text>
          </View>
          <View style={styles.quotaBox}>
            <Text style={styles.quotaNum}>
              {batteryPct}% {isCharging ? '⚡' : ''}
            </Text>
            <Text style={styles.quotaLabel}>{batteryTemp}°C</Text>
          </View>
        </View>

        {/* 1. Connection Mode */}
        <View style={styles.card}>
          <Text style={styles.sectionTitle}>1. Server Connection Mode</Text>
          <View style={styles.row}>
            {(['wifi', 'usb', 'remote'] as ServerMode[]).map(mode => (
              <TouchableOpacity
                key={mode}
                onPress={() => handleServerModeChange(mode)}
                style={[styles.tabBtn, serverMode === mode && styles.tabBtnActive]}>
                <Text style={styles.tabText}>
                  {mode === 'wifi' ? 'Wi-Fi' : mode === 'usb' ? 'USB' : 'Cloud'}
                </Text>
              </TouchableOpacity>
            ))}
          </View>

          {serverMode === 'wifi' && (
            <TextInput
              style={styles.input}
              value={wifiUrl}
              onChangeText={handleWifiUrlChange}
              placeholder="http://192.168.1.80:8000"
              placeholderTextColor="#64748b"
              autoCapitalize="none"
              autoCorrect={false}
              keyboardType="url"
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
              onChangeText={handleRemoteUrlChange}
              placeholder="https://your-tunnel.trycloudflare.com"
              placeholderTextColor="#64748b"
              autoCapitalize="none"
              autoCorrect={false}
              keyboardType="url"
            />
          )}

          <Text style={styles.inputLabel}>Device Name (Auto-Detected Phone Model):</Text>
          <View style={styles.row}>
            <TextInput
              style={[styles.input, { flex: 1, marginRight: 8 }]}
              value={deviceName}
              onChangeText={handleDeviceNameChange}
              placeholder="Phone Model Name"
              placeholderTextColor="#64748b"
              autoCorrect={false}
            />
            <TextInput
              style={[styles.input, { width: 100 }]}
              value={pairingSecret}
              onChangeText={setPairingSecret}
              placeholder="Secret"
              placeholderTextColor="#64748b"
              autoCapitalize="none"
              autoCorrect={false}
            />
          </View>

          <TouchableOpacity style={styles.pairBtn} onPress={pairDeviceWithServer}>
            <Text style={styles.pairBtnText}>
              {deviceToken ? '🔄 Re-Sync Device' : '⚡ 1-Tap Pair Device'}
            </Text>
          </TouchableOpacity>
        </View>

        {/* 2. Detected SIM Slots & USSD Helper */}
        <View style={styles.card}>
          <Text style={styles.sectionTitle}>2. Live Detected SIM Cards</Text>
          <View style={styles.row}>
            <TouchableOpacity
              onPress={() => setSelectedSim(1)}
              style={[styles.simBtn, selectedSim === 1 && styles.simBtnActive]}>
              <Text style={styles.tabText}>
                SIM 1: {simCards[0] ? simCards[0].carrierName : 'Not Detected'}
              </Text>
            </TouchableOpacity>
            <TouchableOpacity
              onPress={() => setSelectedSim(2)}
              style={[styles.simBtn, selectedSim === 2 && styles.simBtnActive]}>
              <Text style={styles.tabText}>
                SIM 2: {simCards[1] ? simCards[1].carrierName : 'Not Detected'}
              </Text>
            </TouchableOpacity>
          </View>

          {/* Quick USSD Balances */}
          <Text style={[styles.inputLabel, { marginTop: 6 }]}>Check SMS Package Balance (USSD):</Text>
          <View style={styles.row}>
            <TouchableOpacity style={styles.ussdBtn} onPress={() => triggerUssd('*100#')}>
              <Text style={styles.ussdText}>*100# (Dialog)</Text>
            </TouchableOpacity>
            <TouchableOpacity style={styles.ussdBtn} onPress={() => triggerUssd('*123#')}>
              <Text style={styles.ussdText}>*123# (Hutch/Airtel)</Text>
            </TouchableOpacity>
            <TouchableOpacity style={styles.ussdBtn} onPress={() => triggerUssd('#170#')}>
              <Text style={styles.ussdText}>#170# (Mobitel)</Text>
            </TouchableOpacity>
          </View>

          {!permissionsGranted && (
            <TouchableOpacity style={styles.permBtn} onPress={requestSmsPermissions}>
              <Text style={styles.pairBtnText}>Grant SMS & Phone State Permissions</Text>
            </TouchableOpacity>
          )}
        </View>

        {/* Start/Stop Button */}
        <TouchableOpacity
          onPress={toggleSenderEngine}
          style={[styles.engineBtn, isRunning ? styles.engineStop : styles.engineStart]}>
          <Text style={styles.engineBtnText}>
            {isRunning ? '🛑 STOP SENDER ENGINE' : '🚀 START SENDER ENGINE'}
          </Text>
        </TouchableOpacity>

        {/* Logs */}
        <View style={styles.card}>
          <Text style={styles.sectionTitle}>Live Activity & Inbound Log</Text>
          {logs.length === 0 ? (
            <Text style={styles.helperText}>No activity yet. Tap Start Sender Engine.</Text>
          ) : (
            logs.map((log, i) => (
              <Text key={i} style={styles.logLine}>
                {log}
              </Text>
            ))
          )}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#020617' },
  content: { padding: 16 },
  headerRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 },
  title: { fontSize: 18, fontWeight: '700', color: '#f8fafc' },
  subtitle: { fontSize: 11, color: '#10b981' },
  oledBtn: { backgroundColor: '#1e293b', paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8 },
  oledBtnText: { color: '#94a3b8', fontSize: 11, fontWeight: 'bold' },
  quotaRow: { flexDirection: 'row', gap: 10, marginBottom: 12 },
  quotaBox: {
    flex: 1,
    backgroundColor: '#0f172a',
    padding: 10,
    borderRadius: 10,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: '#1e293b',
  },
  quotaNum: { color: '#10b981', fontSize: 15, fontWeight: 'bold' },
  quotaLabel: { color: '#64748b', fontSize: 10, marginTop: 2 },
  card: {
    backgroundColor: '#0f172a',
    borderColor: '#1e293b',
    borderWidth: 1,
    borderRadius: 12,
    padding: 14,
    marginBottom: 12,
  },
  sectionTitle: { fontSize: 13, fontWeight: '700', color: '#e2e8f0', marginBottom: 8 },
  inputLabel: { fontSize: 11, color: '#94a3b8', marginBottom: 4 },
  row: { flexDirection: 'row', alignItems: 'center', marginBottom: 8 },
  tabBtn: {
    flex: 1,
    paddingVertical: 8,
    backgroundColor: '#1e293b',
    borderRadius: 8,
    marginRight: 6,
    alignItems: 'center',
  },
  tabBtnActive: { backgroundColor: '#059669' },
  tabText: { color: '#f8fafc', fontSize: 11, fontWeight: '600' },
  input: {
    backgroundColor: '#020617',
    borderColor: '#334155',
    borderWidth: 1,
    borderRadius: 8,
    color: '#f8fafc',
    paddingHorizontal: 10,
    paddingVertical: 6,
    fontSize: 12,
    marginBottom: 8,
  },
  helperText: { color: '#94a3b8', fontSize: 11, marginBottom: 8 },
  pairBtn: { backgroundColor: '#3b82f6', paddingVertical: 10, borderRadius: 8, alignItems: 'center' },
  pairBtnText: { color: '#ffffff', fontWeight: '700', fontSize: 12 },
  simBtn: {
    flex: 1,
    paddingVertical: 9,
    backgroundColor: '#1e293b',
    borderRadius: 8,
    marginRight: 6,
    alignItems: 'center',
  },
  simBtnActive: { backgroundColor: '#10b981' },
  ussdBtn: {
    flex: 1,
    backgroundColor: '#1e293b',
    paddingVertical: 6,
    borderRadius: 6,
    alignItems: 'center',
    marginRight: 4,
    borderWidth: 1,
    borderColor: '#334155',
  },
  ussdText: { color: '#38bdf8', fontSize: 10, fontWeight: '600' },
  permBtn: { backgroundColor: '#f59e0b', paddingVertical: 9, borderRadius: 8, alignItems: 'center', marginTop: 6 },
  engineBtn: { paddingVertical: 14, borderRadius: 12, alignItems: 'center', marginBottom: 12 },
  engineStart: { backgroundColor: '#10b981' },
  engineStop: { backgroundColor: '#ef4444' },
  engineBtnText: { color: '#020617', fontWeight: '900', fontSize: 14 },
  logLine: { color: '#94a3b8', fontSize: 11, fontFamily: 'monospace', marginBottom: 3 },
  oledContainer: { flex: 1, backgroundColor: '#000000', justifyContent: 'center', alignItems: 'center' },
  oledBox: { alignItems: 'center', opacity: 0.5 },
  oledTitle: { color: '#ffffff', fontSize: 12, fontWeight: 'bold', marginBottom: 8 },
  oledStat: { color: '#94a3b8', fontSize: 13, marginVertical: 2 },
  oledSub: { color: '#475569', fontSize: 10, marginTop: 12 },
});