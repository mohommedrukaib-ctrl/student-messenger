package com.studentmessenger

import android.annotation.SuppressLint
import android.app.Activity
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.net.Uri
import android.os.BatteryManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.provider.Telephony
import android.telephony.SmsManager
import android.telephony.SubscriptionManager
import android.telephony.TelephonyManager
import com.facebook.react.bridge.*
import com.facebook.react.modules.core.DeviceEventManagerModule

class SmsModule(private val reactContext: ReactApplicationContext) :
    ReactContextBaseJavaModule(reactContext) {

    override fun getName(): String = "SmsModule"

    private var incomingSmsReceiver: BroadcastReceiver? = null

    @ReactMethod
    fun addListener(eventName: String?) {}

    @ReactMethod
    fun removeListeners(count: Int?) {}

    @ReactMethod
    fun startForegroundEngine(promise: Promise) {
        try {
            val intent = Intent(reactContext, SmsForegroundService::class.java)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                reactContext.startForegroundService(intent)
            } else {
                reactContext.startService(intent)
            }
            registerIncomingSmsListener()
            promise.resolve(true)
        } catch (e: Exception) {
            promise.reject("SERVICE_ERR", e.message, e)
        }
    }

    @ReactMethod
    fun stopForegroundEngine(promise: Promise) {
        try {
            val intent = Intent(reactContext, SmsForegroundService::class.java)
            reactContext.stopService(intent)
            unregisterIncomingSmsListener()
            promise.resolve(true)
        } catch (e: Exception) {
            promise.reject("SERVICE_ERR", e.message, e)
        }
    }

    private fun registerIncomingSmsListener() {
        if (incomingSmsReceiver != null) return

        incomingSmsReceiver = object : BroadcastReceiver() {
            override fun onReceive(context: Context?, intent: Intent?) {
                if (intent?.action == Telephony.Sms.Intents.SMS_RECEIVED_ACTION) {
                    val messages = Telephony.Sms.Intents.getMessagesFromIntent(intent)
                    for (sms in messages) {
                        val map = Arguments.createMap()
                        map.putString("sender", sms.displayOriginatingAddress ?: "")
                        map.putString("message", sms.displayMessageBody ?: "")
                        map.putDouble("timestamp", sms.timestampMillis.toDouble())
                        reactContext
                            .getJSModule(DeviceEventManagerModule.RCTDeviceEventEmitter::class.java)
                            .emit("onSmsReceived", map)
                    }
                }
            }
        }

        val filter = IntentFilter(Telephony.Sms.Intents.SMS_RECEIVED_ACTION)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            reactContext.registerReceiver(incomingSmsReceiver, filter, Context.RECEIVER_EXPORTED)
        } else {
            reactContext.registerReceiver(incomingSmsReceiver, filter)
        }
    }

    private fun unregisterIncomingSmsListener() {
        incomingSmsReceiver?.let {
            try {
                reactContext.unregisterReceiver(it)
            } catch (_: Exception) {}
            incomingSmsReceiver = null
        }
    }

    @ReactMethod
    fun getBatteryTelemetry(promise: Promise) {
        try {
            val ifilter = IntentFilter(Intent.ACTION_BATTERY_CHANGED)
            val bStatus = reactContext.registerReceiver(null, ifilter)
            val level = bStatus?.getIntExtra(BatteryManager.EXTRA_LEVEL, -1) ?: 100
            val scale = bStatus?.getIntExtra(BatteryManager.EXTRA_SCALE, -1) ?: 100
            val batteryPct = ((level / scale.toFloat()) * 100).toInt()

            val tempTenths = bStatus?.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 250) ?: 250
            val tempC = tempTenths / 10.0

            val status = bStatus?.getIntExtra(BatteryManager.EXTRA_STATUS, -1) ?: -1
            val isCharging = status == BatteryManager.BATTERY_STATUS_CHARGING || status == BatteryManager.BATTERY_STATUS_FULL

            val result = Arguments.createMap()
            result.putInt("batteryLevel", batteryPct)
            result.putDouble("batteryTemp", tempC)
            result.putBoolean("isCharging", isCharging)
            promise.resolve(result)
        } catch (e: Exception) {
            val result = Arguments.createMap()
            result.putInt("batteryLevel", 100)
            result.putDouble("batteryTemp", 25.0)
            result.putBoolean("isCharging", false)
            promise.resolve(result)
        }
    }

    @SuppressLint("MissingPermission")
    @ReactMethod
    fun getSimCards(promise: Promise) {
        try {
            val subManager = reactContext.getSystemService(Context.TELEPHONY_SUBSCRIPTION_SERVICE) as SubscriptionManager
            val telManager = reactContext.getSystemService(Context.TELEPHONY_SERVICE) as TelephonyManager
            val infoList = subManager.activeSubscriptionInfoList ?: emptyList()
            val result = Arguments.createArray()

            for (info in infoList) {
                val map = Arguments.createMap()
                val slotIdx = info.simSlotIndex + 1
                map.putInt("slotIndex", slotIdx)
                map.putInt("subscriptionId", info.subscriptionId)

                // High-accuracy carrier name extraction for Sri Lanka
                var carrier = info.carrierName?.toString()?.trim() ?: ""
                val displayName = info.displayName?.toString()?.trim() ?: ""

                if (carrier.isEmpty() || carrier.equals("Carrier", ignoreCase = true) || carrier.equals("Android", ignoreCase = true)) {
                    if (displayName.isNotEmpty()) {
                        carrier = displayName
                    }
                }

                // Check telephony manager for this specific SIM subscription if needed
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N && (carrier.isEmpty() || carrier.equals("Cellular", ignoreCase = true))) {
                    try {
                        val subTel = telManager.createForSubscriptionId(info.subscriptionId)
                        val simOp = subTel.simOperatorName?.trim() ?: ""
                        val netOp = subTel.networkOperatorName?.trim() ?: ""
                        if (simOp.isNotEmpty()) {
                            carrier = simOp
                        } else if (netOp.isNotEmpty()) {
                            carrier = netOp
                        }
                    } catch (_: Exception) {}
                }

                if (carrier.isEmpty()) {
                    carrier = "SIM $slotIdx"
                }

                map.putString("carrierName", carrier)
                map.putString("number", info.number ?: "")
                result.pushMap(map)
            }
            promise.resolve(result)
        } catch (e: Exception) {
            promise.reject("SIM_READ_ERROR", e.message, e)
        }
    }

    @ReactMethod
    fun dialUssdCode(code: String, promise: Promise) {
        try {
            val encoded = Uri.encode(code)
            val intent = Intent(Intent.ACTION_CALL, Uri.parse("tel:$encoded"))
            intent.flags = Intent.FLAG_ACTIVITY_NEW_TASK
            reactContext.startActivity(intent)
            promise.resolve(true)
        } catch (e: Exception) {
            promise.reject("USSD_ERR", e.message, e)
        }
    }

    @SuppressLint("MissingPermission")
    @ReactMethod
    fun sendSms(
        phoneNumber: String,
        message: String,
        simSlot: Int,
        jobId: String,
        promise: Promise
    ) {
        try {
            val subManager = reactContext.getSystemService(Context.TELEPHONY_SUBSCRIPTION_SERVICE) as SubscriptionManager
            val activeSims = subManager.activeSubscriptionInfoList ?: emptyList()
            val matchedSim = activeSims.find { (it.simSlotIndex + 1) == simSlot } ?: activeSims.firstOrNull()

            @Suppress("DEPRECATION")
            val smsManager: SmsManager = if (matchedSim != null && matchedSim.subscriptionId != SubscriptionManager.INVALID_SUBSCRIPTION_ID) {
                SmsManager.getSmsManagerForSubscriptionId(matchedSim.subscriptionId)
            } else {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                    reactContext.getSystemService(SmsManager::class.java) ?: SmsManager.getDefault()
                } else {
                    SmsManager.getDefault()
                }
            }

            val timestamp = System.currentTimeMillis()
            val sentAction = "SMS_SENT_${jobId}_$timestamp"
            val deliveredAction = "SMS_DELIVERED_${jobId}_$timestamp"
            val flags = PendingIntent.FLAG_ONE_SHOT or PendingIntent.FLAG_IMMUTABLE

            var isPromiseSettled = false
            val mainHandler = Handler(Looper.getMainLooper())

            val sentReceiver = object : BroadcastReceiver() {
                override fun onReceive(context: Context?, intent: Intent?) {
                    try {
                        reactContext.unregisterReceiver(this)
                    } catch (_: Exception) {}
                    if (isPromiseSettled) return
                    isPromiseSettled = true

                    val map = Arguments.createMap()
                    map.putString("jobId", jobId)
                    if (resultCode == Activity.RESULT_OK) {
                        map.putString("status", "submitted")
                    } else {
                        map.putString("status", "failed")
                        val readableError = when (resultCode) {
                            124 -> "Tower error (Code 124): No SMS balance or tower reject on this SIM."
                            SmsManager.RESULT_ERROR_GENERIC_FAILURE -> "Generic Radio Failure (Check SIM balance)"
                            SmsManager.RESULT_ERROR_NO_SERVICE -> "No Cellular Service on this SIM"
                            SmsManager.RESULT_ERROR_RADIO_OFF -> "Airplane mode or Radio Off"
                            else -> "SmsManager error code: $resultCode"
                        }
                        map.putString("error", readableError)
                    }
                    promise.resolve(map)
                }
            }

            val deliveredReceiver = object : BroadcastReceiver() {
                override fun onReceive(context: Context?, intent: Intent?) {
                    try {
                        reactContext.unregisterReceiver(this)
                    } catch (_: Exception) {}
                    if (resultCode == Activity.RESULT_OK) {
                        val eventData = Arguments.createMap()
                        eventData.putString("jobId", jobId)
                        eventData.putString("status", "delivered")
                        reactContext
                            .getJSModule(DeviceEventManagerModule.RCTDeviceEventEmitter::class.java)
                            .emit("onSmsDelivered", eventData)
                    }
                }
            }

            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                reactContext.registerReceiver(sentReceiver, IntentFilter(sentAction), Context.RECEIVER_EXPORTED)
                reactContext.registerReceiver(deliveredReceiver, IntentFilter(deliveredAction), Context.RECEIVER_EXPORTED)
            } else {
                reactContext.registerReceiver(sentReceiver, IntentFilter(sentAction))
                reactContext.registerReceiver(deliveredReceiver, IntentFilter(deliveredAction))
            }

            mainHandler.postDelayed({
                if (!isPromiseSettled) {
                    isPromiseSettled = true
                    try {
                        reactContext.unregisterReceiver(sentReceiver)
                    } catch (_: Exception) {}
                    val map = Arguments.createMap()
                    map.putString("status", "submitted")
                    map.putString("jobId", jobId)
                    map.putString("note", "dispatched")
                    promise.resolve(map)
                }
            }, 4000)

            val parts = smsManager.divideMessage(message)
            if (parts.size > 1) {
                val sentIntents = ArrayList<PendingIntent>()
                val deliveredIntents = ArrayList<PendingIntent>()
                for (i in parts.indices) {
                    sentIntents.add(PendingIntent.getBroadcast(reactContext, i, Intent(sentAction), flags))
                    deliveredIntents.add(PendingIntent.getBroadcast(reactContext, i, Intent(deliveredAction), flags))
                }
                smsManager.sendMultipartTextMessage(phoneNumber, null, parts, sentIntents, deliveredIntents)
            } else {
                val sentPI = PendingIntent.getBroadcast(reactContext, 0, Intent(sentAction), flags)
                val deliveredPI = PendingIntent.getBroadcast(reactContext, 0, Intent(deliveredAction), flags)
                smsManager.sendTextMessage(phoneNumber, null, message, sentPI, deliveredPI)
            }
        } catch (e: Exception) {
            val map = Arguments.createMap()
            map.putString("status", "failed")
            map.putString("error", e.message ?: "Native SMS exception")
            map.putString("jobId", jobId)
            promise.resolve(map)
        }
    }
}