package com.studentmessenger

import android.annotation.SuppressLint
import android.app.Activity
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.telephony.SmsManager
import android.telephony.SubscriptionManager
import com.facebook.react.bridge.*
import com.facebook.react.modules.core.DeviceEventManagerModule

class SmsModule(private val reactContext: ReactApplicationContext) :
    ReactContextBaseJavaModule(reactContext) {

    override fun getName(): String = "SmsModule"

    // Required methods for React Native NativeEventEmitter
    @ReactMethod
    fun addListener(eventName: String?) {
        // Keep empty: Event listener registration handled by React Native
    }

    @ReactMethod
    fun removeListeners(count: Int?) {
        // Keep empty: Event listener removal handled by React Native
    }

    @ReactMethod
    fun startForegroundEngine(promise: Promise) {
        try {
            val intent = Intent(reactContext, SmsForegroundService::class.java)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                reactContext.startForegroundService(intent)
            } else {
                reactContext.startService(intent)
            }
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
            promise.resolve(true)
        } catch (e: Exception) {
            promise.reject("SERVICE_ERR", e.message, e)
        }
    }

    @SuppressLint("MissingPermission")
    @ReactMethod
    fun getSimCards(promise: Promise) {
        try {
            val subManager = reactContext.getSystemService(Context.TELEPHONY_SUBSCRIPTION_SERVICE) as SubscriptionManager
            val infoList = subManager.activeSubscriptionInfoList ?: emptyList()
            val result = Arguments.createArray()
            for (info in infoList) {
                val map = Arguments.createMap()
                map.putInt("slotIndex", info.simSlotIndex + 1)
                map.putInt("subscriptionId", info.subscriptionId)
                map.putString("carrierName", info.carrierName?.toString() ?: "Carrier")
                map.putString("number", info.number ?: "")
                result.pushMap(map)
            }
            promise.resolve(result)
        } catch (e: Exception) {
            promise.reject("SIM_READ_ERROR", e.message, e)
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

            val smsManager: SmsManager = if (matchedSim != null) {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                    reactContext.getSystemService(SmsManager::class.java)
                        .createForSubscriptionId(matchedSim.subscriptionId)
                } else {
                    @Suppress("DEPRECATION")
                    SmsManager.getSmsManagerForSubscriptionId(matchedSim.subscriptionId)
                }
            } else {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                    reactContext.getSystemService(SmsManager::class.java)
                } else {
                    @Suppress("DEPRECATION")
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
                        map.putString("error", "SmsManager error code: $resultCode")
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

            // CRITICAL: Must be RECEIVER_EXPORTED so Android Telephony service can deliver the broadcast
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                reactContext.registerReceiver(sentReceiver, IntentFilter(sentAction), Context.RECEIVER_EXPORTED)
                reactContext.registerReceiver(deliveredReceiver, IntentFilter(deliveredAction), Context.RECEIVER_EXPORTED)
            } else {
                reactContext.registerReceiver(sentReceiver, IntentFilter(sentAction))
                reactContext.registerReceiver(deliveredReceiver, IntentFilter(deliveredAction))
            }

            // Watchdog Timeout: auto-resolve if carrier callback is delayed beyond 4 seconds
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