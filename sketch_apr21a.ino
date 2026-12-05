const uint8_t POT[3]  = {A0, A1, A2};
const uint8_t LED[3]  = {3, 5, 6};
const char*  NAME[3]  = {"hall", "toilet", "kitchen"};
const uint8_t BTN = 2;

unsigned long tSend = 0;
bool btnPrev = HIGH;

void setup() {
  Serial.begin(9600);
  Serial.setTimeout(20);
  for (int i = 0; i < 3; i++) {
    pinMode(LED[i], OUTPUT);
    digitalWrite(LED[i], LOW);
  }
  pinMode(BTN, INPUT_PULLUP);
}

void loop() {
  if (millis() - tSend >= 300) {
    tSend = millis();
    for (int i = 0; i < 3; i++) {
      int raw = analogRead(POT[i]);
      float dist = raw * 398.0 / 1023.0 + 2.0;   // 2..400 см
      Serial.print(NAME[i]);
      Serial.print(';');
      Serial.println(dist, 1);
    }
  }

  bool now = digitalRead(BTN);
  if (btnPrev == HIGH && now == LOW) {
    Serial.println("btn;mode");
    delay(50);
  }
  btnPrev = now;

  while (Serial.available()) {
    String s = Serial.readStringUntil('\n');
    s.trim();
    int p = s.indexOf(';');
    if (p < 0) continue;
    String room = s.substring(0, p);
    int val = s.substring(p + 1).toInt();
    for (int i = 0; i < 3; i++)
      if (room == NAME[i]) digitalWrite(LED[i], val ? HIGH : LOW);
  }
}
