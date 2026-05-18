#include <Arduino.h>

// ── Pin Definitions ────────────────────────────────────────
// NORTH
#define NORTH_RED    2
#define NORTH_YELLOW 4
#define NORTH_GREEN  5

// SOUTH
#define SOUTH_RED    18
#define SOUTH_YELLOW 19
#define SOUTH_GREEN  21

// EAST
#define EAST_RED     22
#define EAST_YELLOW  23
#define EAST_GREEN   25

// WEST
#define WEST_RED     26
#define WEST_YELLOW  27
#define WEST_GREEN   32

// Pedestrian / Buzzer
#define PED_LED      33
#define BUZZER       15

// ── All lane pins for easy looping ────────────────────────
const int RED_PINS[]    = {NORTH_RED,    SOUTH_RED,    EAST_RED,    WEST_RED};
const int YELLOW_PINS[] = {NORTH_YELLOW, SOUTH_YELLOW, EAST_YELLOW, WEST_YELLOW};
const int GREEN_PINS[]  = {NORTH_GREEN,  SOUTH_GREEN,  EAST_GREEN,  WEST_GREEN};
const String LANE_NAMES[] = {"NORTH", "SOUTH", "EAST", "WEST"};
const int NUM_LANES = 4;

String inputBuffer = "";

// ── Helpers ────────────────────────────────────────────────
void allRed() {
  for (int i = 0; i < NUM_LANES; i++) {
    digitalWrite(RED_PINS[i],    HIGH);
    digitalWrite(YELLOW_PINS[i], LOW);
    digitalWrite(GREEN_PINS[i],  LOW);
  }
  digitalWrite(PED_LED, LOW);
}

void setGreen(int laneIndex) {
  allRed();
  digitalWrite(RED_PINS[laneIndex],   LOW);
  digitalWrite(GREEN_PINS[laneIndex], HIGH);
}

int laneIndex(String lane) {
  for (int i = 0; i < NUM_LANES; i++) {
    if (LANE_NAMES[i] == lane) return i;
  }
  return -1;
}

void buzzEmergency() {
  // Short beep pattern for ambulance
  for (int i = 0; i < 3; i++) {
    digitalWrite(BUZZER, HIGH);
    delay(150);
    digitalWrite(BUZZER, LOW);
    delay(100);
  }
}

// ── Command Parser ─────────────────────────────────────────
void handleCommand(String cmd) {
  cmd.trim();
  cmd.toUpperCase();

  Serial.print("[CMD] ");
  Serial.println(cmd);

  // EMERGENCY_<LANE>
  if (cmd.startsWith("EMERGENCY_")) {
    String lane = cmd.substring(10);
    int idx = laneIndex(lane);
    if (idx >= 0) {
      setGreen(idx);
      buzzEmergency();
    }
    return;
  }


  // PED — pedestrian phase: all yellow + ped LED + buzzer
if (cmd == "PED") {
  for (int i = 0; i < NUM_LANES; i++) {
    digitalWrite(RED_PINS[i],    LOW);
    digitalWrite(YELLOW_PINS[i], HIGH);
    digitalWrite(GREEN_PINS[i],  LOW);
  }
  
  return;
}

  // IDLE — all red, everything off
  if (cmd == "IDLE") {
    allRed();
    return;
  }

  // <LANE>_BLOCKED_... — green for the lane, yellow for blocked ones
  if (cmd.indexOf("_BLOCKED_") >= 0) {
    int sep = cmd.indexOf("_BLOCKED_");
    String greenLane = cmd.substring(0, sep);
    String blockedStr = cmd.substring(sep + 9);

    int idx = laneIndex(greenLane);
    if (idx >= 0) setGreen(idx);

    // Flash yellow on blocked lanes
    int start = 0;
    while (start < blockedStr.length()) {
      int end = blockedStr.indexOf('_', start);
      if (end == -1) end = blockedStr.length();
      String bLane = blockedStr.substring(start, end);
      int bIdx = laneIndex(bLane);
      if (bIdx >= 0) {
        digitalWrite(RED_PINS[bIdx],    LOW);
        digitalWrite(YELLOW_PINS[bIdx], HIGH);
        digitalWrite(GREEN_PINS[bIdx],  LOW);
      }
      start = end + 1;
    }
    return;
  }

  // Plain <LANE> — normal green
  int idx = laneIndex(cmd);
  if (idx >= 0) {
    setGreen(idx);
    return;
  }

  Serial.println("[WARN] Unknown command ignored.");
}

// ── Setup ──────────────────────────────────────────────────
void setup() {
  Serial.begin(115200);

  int allPins[] = {
    NORTH_RED, NORTH_YELLOW, NORTH_GREEN,
    SOUTH_RED, SOUTH_YELLOW, SOUTH_GREEN,
    EAST_RED,  EAST_YELLOW,  EAST_GREEN,
    WEST_RED,  WEST_YELLOW,  WEST_GREEN,
    PED_LED, BUZZER
  };
  for (int pin : allPins) {
    pinMode(pin, OUTPUT);
    digitalWrite(pin, LOW);
  }

  allRed();
  Serial.println("[ESP32] Ready. Waiting for commands...");
}

// ── Loop ───────────────────────────────────────────────────
void loop() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') {
      if (inputBuffer.length() > 0) {
        handleCommand(inputBuffer);
        inputBuffer = "";
      }
    } else {
      inputBuffer += c;
    }
  }
}