#!/usr/bin/env bash
# Build do APK Colecao 360 sem Gradle: aapt2 + javac + d8 + zipalign + apksigner
set -euo pipefail
# Senha da chave de assinatura: defina KEYSTORE_PASS no ambiente.
# A chave oficial do app e privada do autor; para compilar a sua versao,
# gere a sua propria chave (o script cria uma se keystore.jks nao existir).
KEYSTORE_PASS="${KEYSTORE_PASS:?Defina KEYSTORE_PASS com a senha da sua keystore}"
cd "$(dirname "$0")"
if ! command -v java >/dev/null 2>&1; then
  for d in "$HOME"/workspace/jdk/jdk-17*/bin; do
    [ -x "$d/java" ] && PATH="$d:$PATH" && break
  done
fi
SDK="${ANDROID_SDK:-$HOME/Android/Sdk}"
BT="$SDK/build-tools/34.0.0"
PLATFORM="$SDK/platforms/android-34/android.jar"
OUT="${OUT:-$PWD/colecao-360.apk}"
BUILD=build
rm -rf "$BUILD" && mkdir -p "$BUILD/classes" "$BUILD/dex" "$(dirname "$OUT")"

echo "== recursos =="
"$BT/aapt2" compile --dir res -o "$BUILD/res.zip"
"$BT/aapt2" link -o "$BUILD/app-unsigned.apk" \
  -I "$PLATFORM" --manifest AndroidManifest.xml \
  -A assets -0 webp --min-sdk-version 28 --target-sdk-version 34 \
  "$BUILD/res.zip"

echo "== java =="
javac -encoding UTF-8 -source 8 -target 8 -classpath "$PLATFORM" -d "$BUILD/classes" \
  src/com/colecao360/app/MainActivity.java

echo "== dex =="
"$BT/d8" --lib "$PLATFORM" --min-api 28 --output "$BUILD/dex" \
  $(find "$BUILD/classes" -name '*.class')

echo "== empacotar =="
cd "$BUILD"
zip -q app-unsigned.apk -j dex/classes.dex
cd ..
"$BT/zipalign" -f 4 "$BUILD/app-unsigned.apk" "$BUILD/app-aligned.apk"

if [ ! -f keystore.jks ]; then
  echo "== gerando chave de assinatura (uso pessoal) =="
  keytool -genkeypair -keystore keystore.jks -alias colecao360 \
    -keyalg RSA -keysize 2048 -validity 10000 \
    -storepass "$KEYSTORE_PASS" -keypass "$KEYSTORE_PASS" \
    -dname "CN=Colecao 360, O=Pessoal, C=BR" >/dev/null 2>&1
fi

echo "== assinar =="
"$BT/apksigner" sign --ks keystore.jks --ks-pass "pass:$KEYSTORE_PASS" \
  --key-pass "pass:$KEYSTORE_PASS" --min-sdk-version 21 \
  --v1-signing-enabled false --v2-signing-enabled true \
  --v3-signing-enabled true --v4-signing-enabled false \
  --out "$OUT" "$BUILD/app-aligned.apk"

echo "== verificar =="
"$BT/apksigner" verify --verbose "$OUT" > "$BUILD/verify.txt"
head -5 "$BUILD/verify.txt"
"$BT/aapt2" dump badging "$OUT" > "$BUILD/badging.txt"
head -8 "$BUILD/badging.txt"
ls -lh "$OUT"
echo "APK pronto: $OUT"
