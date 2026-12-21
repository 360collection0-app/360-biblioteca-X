# Código-fonte do Coleção 360

Código do aplicativo Android **Coleção 360** (versão 1.7), um
organizador de coleção de jogos de Xbox 360, PlayStation 2 e Xbox clássico. É um app híbrido: uma
WebView com toda a interface e a lógica em HTML/JavaScript, e uma ponte
nativa em Java para rede, arquivos e pacotes da Aurora. Sem Gradle, sem
servidor: os dados de cada pessoa ficam no próprio celular.

## Estrutura

- `AndroidManifest.xml` — manifesto do app (Android 9 ou mais novo,
  única permissão: internet)
- `src/com/colecao360/app/MainActivity.java` — atividade principal e
  ponte nativa (WebView, downloads, cache, pacote Aurora, conta Xbox)
- `assets/index.html` — interface e lógica do app
- `assets/catalog.js` — catálogo com 7.527 jogos
- `assets/meta.js` — dados dos jogos (gênero, ano, desenvolvedora etc.)
- `assets/synopses.js` — sinopses embutidas, em português para mais de
  1.500 jogos (fontes e licenças no README principal)
- `assets/ps2.js` — catálogo de PS2 com 4.757 jogos (só metadados;
  fontes no cabeçalho do arquivo e no README principal)
- `assets/xb.js` — catálogo do Xbox clássico com 1.067 jogos (só
  metadados; fontes no cabeçalho do arquivo e no README principal)
- `tools/` — scripts que geram catálogo, dados, sinopses, arte e capas,
  e os testes automatizados de cada versão
- `build.sh` — compila e assina o APK

## Como compilar

Requer JDK 17 e o Android SDK (build-tools 34 e plataforma android-34).
O build usa `aapt2`, `javac`, `d8`, `zipalign` e `apksigner`:

```bash
export ANDROID_SDK="$HOME/Android/Sdk"   # caminho do seu SDK
export KEYSTORE_PASS="senha-da-sua-chave"
./build.sh
```

A chave de assinatura oficial do app é privada do autor e não está
neste repositório. Se `keystore.jks` não existir, o script gera uma
chave nova para você — o APK resultante instala normalmente, mas não
atualiza por cima da versão oficial, porque a assinatura é outra.

## O que não está neste repositório

- **Capas embutidas** (`assets/covers/`, 6.448 imagens WebP do Xbox 360,
  `assets/ps2covers/`, capas dos jogos de PS2 mais populares, e
  `assets/xbcovers/`, 400 capas do Xbox clássico): as do
  360 são geradas pelo script `tools/build_covers.py` a partir da mesma
  fonte pública que a Aurora usa (XboxUnity). Sem elas, o app baixa as
  capas sob demanda, como nas versões anteriores.
- **Capas e fundos de ports** (`assets/ports/`): imagens binárias dos
  ports da seção Aurora.
- **Arte, fundos e sons** (`assets/art/`, `assets/bg/`, `assets/sfx/`,
  `res/`): arquivos binários gerados pelos scripts em `tools/`.
- **Dados brutos de build** e a **chave de assinatura**: ficam fora por
  tamanho e por segurança, respectivamente.

## Aviso

Projeto de fã, não-oficial, sem ligação com a Microsoft, com o Xbox,
com a Sony ou com o PlayStation.
O app é apenas um organizador de coleção: não baixa jogos nem
atualizações de título (TU) e não oferece links de download de jogos.
