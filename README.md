# Embed-UltraSmooth - Smart Classroom (ExamBarier)

ESP32 sensor nodes -> ESP-NOW -> gateway -> NETPIE (MQTT/TLS) -> web dashboard, with alerts and a small on-device AI.

## Team

| Role | Member |
|---|---|
| Sensor Node Engineer | Phurisorn Talungjit |
| Gateway & Actuator Engineer | Pongsakorn Saengnak |
| ML Engineer | Kittipakorn Seenak |
| Cloud & Alert Engineer | Nathanicha Sornbundit |
| Web Dashboard Developer + Integration | Nattakan Banjongrak |

## Layout (planned)

- `node/` - sensor node firmware (PlatformIO)
- `gateway/` - gateway firmware (PlatformIO)
- `common/` - node<->gateway protocol and sensor drivers
- `ai/` - data logging and model training
- `dashboard/` - static web dashboard
- `docs/` - wiring, message format, cloud setup, test plan
