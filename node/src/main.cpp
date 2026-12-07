// Sensor node (outdoor) - Smart Classroom
//
// Step 1: read outdoor PM2.5/PM10 (PMS5003), temperature/humidity (SHT31), rain and smoke (MQ-2)
// and print every reading to Serial. Sending to the gateway over ESP-NOW comes next.

#include <Arduino.h>
#include <Wire.h>

#include "config.h"
#include "protocol.h"
#include "drivers/pms5003.h"
#include "drivers/sht31.h"

static Pms5003 pms;
static Sht31 sht;
static uint32_t seqCounter[1 + SIM_EXTRA_NODES] = {0};

// ---------------------------------------------------------------- readings
static void fillHeader(SensorPacket &p, const char *id, int slot) {
  memset(&p, 0, sizeof(p));
  p.type = MSG_SENSOR;
  p.version = PROTO_VERSION;
  strncpy(p.node_id, id, NODE_ID_LEN - 1);
  p.seq = ++seqCounter[slot];
  p.uptime_ms = millis();
}

static SensorPacket readRealNode() {
  SensorPacket p;
  fillHeader(p, NODE_ID, 0);

  if (millis() - pms.lastFrameMs() < PMS_STALE_MS && pms.lastFrameMs() != 0) {
    p.pm25 = pms.pm25();
    p.pm10 = pms.pm10();
    p.sensor_flags |= SF_PMS;
  } else {
    p.pm25 = p.pm10 = NAN;
  }

  float t, h;
  if (sht.read(t, h)) {
    p.temp_c = t;
    p.rh = h;
    p.sensor_flags |= SF_SHT;
  } else {
    p.temp_c = p.rh = NAN;
  }

  p.rain_raw = analogRead(PIN_RAIN_AO);
  p.raining = p.rain_raw < RAIN_WET_THRESHOLD;
  p.sensor_flags |= SF_RAIN;

  // MQ-2: average 8 samples to smooth ADC noise
  uint32_t sum = 0;
  for (int i = 0; i < 8; i++) sum += analogRead(PIN_SMOKE_AO);
  p.smoke_raw = sum / 8;
  if (millis() > SMOKE_WARMUP_MS) { // heater still warming up -> not valid yet
    p.smoky = p.smoke_raw > SMOKE_THRESHOLD;
    p.sensor_flags |= SF_SMOKE;
  }
  return p;
}

// ---------------------------------------------------------------- setup/loop
void setup() {
  Serial.begin(115200);
  pinMode(PIN_LED, OUTPUT);
  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
  if (!sht.begin()) Serial.println("[node] SHT31 not found");
  pms.begin(Serial2, PIN_PMS_RX, PIN_PMS_TX);
  analogReadResolution(12);
  Serial.printf("[node] %s sensors ready\n", NODE_ID);
}

void loop() {
  pms.poll(); // keep parsing PMS5003 frames between readings

  static uint32_t lastRead = 0;
  if (millis() - lastRead >= SEND_INTERVAL_MS) {
    lastRead = millis();
    SensorPacket p = readRealNode();
    Serial.printf("[node] seq=%lu pm25=%.0f temp=%.1f rh=%.0f rain=%u(%u) smoke=%u(%u)%s\n",
                  p.seq, p.pm25, p.temp_c, p.rh, p.raining, p.rain_raw, p.smoky, p.smoke_raw,
                  (p.sensor_flags & SF_SMOKE) ? "" : " warming-up");
  }
  delay(5);
}
