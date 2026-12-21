<template>
  <div class="login-backdrop" aria-hidden="true">
    <div class="atmosphere atmosphere--cloud" />
    <div class="atmosphere atmosphere--edge" />
    <svg class="infrastructure-map" viewBox="0 0 1600 1000" fill="none" preserveAspectRatio="xMidYMid slice" focusable="false">
      <defs>
        <pattern id="login-grid" width="56" height="56" patternUnits="userSpaceOnUse"><path d="M56 0H0V56" stroke="currentColor" stroke-width=".6" /></pattern>
        <pattern id="login-grid-detail" width="224" height="224" patternUnits="userSpaceOnUse"><path d="M0 8V0H8M216 0H224V8M224 216V224H216M8 224H0V216" stroke="currentColor" stroke-width="1" /></pattern>
        <radialGradient id="login-map-fade"><stop offset=".25" stop-color="white" stop-opacity=".12" /><stop offset=".72" stop-color="white" stop-opacity=".8" /><stop offset="1" stop-color="white" stop-opacity=".1" /></radialGradient>
        <linearGradient id="login-link" x1="200" y1="0" x2="1400" y2="900" gradientUnits="userSpaceOnUse"><stop stop-color="#65cefa" stop-opacity=".12" /><stop offset=".45" stop-color="#65cefa" stop-opacity=".55" /><stop offset="1" stop-color="#73dfb2" stop-opacity=".18" /></linearGradient>
        <linearGradient id="login-node-face" x1="0" y1="0" x2="0" y2="120" gradientUnits="userSpaceOnUse"><stop stop-color="#132b3e" stop-opacity=".8" /><stop offset="1" stop-color="#0a1522" stop-opacity=".6" /></linearGradient>
        <mask id="login-grid-mask"><rect width="1600" height="1000" fill="url(#login-map-fade)" /></mask>
        <symbol id="login-server" viewBox="0 0 100 132">
          <path d="M10 22 50 2 90 22 50 42Z" fill="#142b3d" /><path d="M10 22 50 42V128L10 108Z" fill="#0b1b2a" /><path d="M50 42 90 22V108L50 128Z" fill="url(#login-node-face)" />
          <path d="M10 22 50 2 90 22V108L50 128 10 108ZM10 22 50 42 90 22M50 42V128M10 50 50 70 90 50M10 78 50 98 90 78" stroke="currentColor" />
          <path d="m60 59 19-10m-19 38 19-10m-19 38 19-10" stroke="currentColor" stroke-width="2" opacity=".6" />
          <path d="m20 42 5 2.5m-5 25.5 5 2.5m-5 25.5 5 2.5" stroke="#73dfb2" stroke-width="2" />
        </symbol>
        <symbol id="login-cluster" viewBox="0 0 120 120">
          <path d="m60 6 47 27v54l-47 27-47-27V33Z" fill="#0d2131" stroke="currentColor" /><path d="m60 22 33 19v38L60 98 27 79V41Z" stroke="currentColor" opacity=".25" />
          <path d="m60 40 17 10v20L60 80 43 70V50Zm0 0V27m17 23 12-7M77 70l12 7M60 80v13M43 70l-12 7m12-27-12-7M43 50l17 10 17-10M60 60v20" stroke="currentColor" stroke-width="1.5" />
          <circle cx="60" cy="27" r="3" fill="currentColor" /><circle cx="89" cy="43" r="3" fill="currentColor" /><circle cx="89" cy="77" r="3" fill="currentColor" /><circle cx="60" cy="93" r="3" fill="currentColor" /><circle cx="31" cy="77" r="3" fill="currentColor" /><circle cx="31" cy="43" r="3" fill="currentColor" />
        </symbol>
        <symbol id="login-cloud" viewBox="0 0 160 92">
          <path d="M40 73h78a24 24 0 0 0 3-48A39 39 0 0 0 47 23a25 25 0 0 0-7 50Z" fill="#0d2030" stroke="currentColor" stroke-width="1.2" />
          <path d="M61 70V51m19 19V42m19 28V51M49 82h62" stroke="currentColor" opacity=".45" /><circle cx="80" cy="40" r="3" fill="currentColor" />
        </symbol>
      </defs>

      <g class="map-grid" mask="url(#login-grid-mask)"><rect width="1600" height="1000" fill="url(#login-grid)" /><rect width="1600" height="1000" fill="url(#login-grid-detail)" /></g>
      <g class="orbital-lines"><ellipse cx="800" cy="520" rx="710" ry="338" /><ellipse cx="800" cy="520" rx="762" ry="385" stroke-dasharray="3 12" /><path d="M86 500h120m1188 0h120M800 96v46m0 710v54" /></g>
      <g class="network-links" stroke="url(#login-link)">
        <path d="M196 330V200H444V127H1120V205H1420V340" />
        <path d="M147 393v251l158 92h228M1456 438v207l-180 108h-210" />
        <path d="M148 674 416 828h291l120 68h330l259-149V594" />
        <path d="M229 290h107l69-40h190M1377 296h-110l-70-41h-168" />
        <path d="M250 844h159l84 48h165M1326 850h-130l-79 46H957" />
        <path d="M349 151h-80l-58 34H106M1246 132h86l72 42h90" stroke-dasharray="3 8" />
      </g>
      <g class="signal-packets" stroke="var(--color-primary-light)" stroke-width="2">
        <path d="M196 330V200H444V127H1120V205H1420V340" />
        <path d="M148 674 416 828h291l120 68h330l259-149V594" />
      </g>
      <g class="network-joints">
        <circle cx="196" cy="200" r="4" /><circle cx="444" cy="127" r="4" /><circle cx="1120" cy="127" r="4" /><circle cx="1420" cy="205" r="4" /><circle cx="148" cy="644" r="4" /><circle cx="416" cy="828" r="4" /><circle cx="827" cy="896" r="4" /><circle cx="1276" cy="753" r="4" />
      </g>

      <g class="cloud-zone">
        <use href="#login-cloud" x="114" y="258" width="164" height="95" />
        <path d="M195 353v33m-14-12 14 12 14-12" stroke="currentColor" /><text x="195" y="244" text-anchor="middle">MULTI-CLOUD</text>
        <circle class="node-aura" cx="195" cy="306" r="91" stroke-dasharray="1 11" />
      </g>
      <g class="cluster-zone">
        <use href="#login-cluster" x="1350" y="318" width="130" height="130" />
        <text x="1415" y="479" text-anchor="middle">KUBERNETES</text><path d="M1376 492h78" stroke="currentColor" opacity=".35" />
      </g>
      <g class="server-zone">
        <use href="#login-server" x="90" y="646" width="90" height="120" /><use href="#login-server" x="152" y="682" width="90" height="120" />
        <text x="111" y="815">ASSET INVENTORY</text>
        <use href="#login-server" x="1280" y="710" width="82" height="108" /><use href="#login-server" x="1338" y="677" width="82" height="108" /><use href="#login-server" x="1396" y="644" width="82" height="108" />
        <text x="1390" y="848" text-anchor="middle">CLOUD RESOURCES</text>
      </g>
      <g class="telemetry-zone">
        <path d="M1094 104h180v53h-180Z" fill="#0a1b29" stroke="currentColor" /><path d="M1107 139h20l8-17 12 25 11-14h21l9-18 11 27 9-10h51" stroke="currentColor" stroke-width="1.2" />
        <text x="1094" y="90">OBSERVABILITY</text><circle cx="1260" cy="116" r="2" fill="currentColor" />
      </g>
      <g class="topology-zone">
        <path d="m373 100 34-20 34 20v40l-34 20-34-20Zm68 40 37 21m-71-1v31m-34-51-35 20" stroke="currentColor" />
        <path d="m407 105 13 8v15l-13 8-13-8v-15Z" fill="currentColor" fill-opacity=".15" stroke="currentColor" /><circle cx="478" cy="161" r="5" stroke="currentColor" /><circle cx="407" cy="191" r="5" stroke="currentColor" /><circle cx="338" cy="160" r="5" stroke="currentColor" />
        <text x="455" y="114">CONTROL PLANE</text>
      </g>
      <g class="bottom-telemetry">
        <path d="m590 916 20-12h100l20 12-20 12H610Z" stroke="currentColor" /><path d="M638 915h7m9 0h7m9 0h7m9 0h7" stroke="currentColor" stroke-width="2" />
        <text x="800" y="955" text-anchor="middle">INFRASTRUCTURE · CONNECTED</text>
      </g>
    </svg>
    <div class="map-vignette" />
  </div>
</template>

<style scoped>
.login-backdrop{position:absolute;inset:0;overflow:hidden;pointer-events:none;user-select:none;z-index:0;background:var(--bg-page)}
.atmosphere{position:absolute;width:70vw;height:70vw;max-height:1000px;max-width:1000px;border-radius:50%;opacity:.55}
.atmosphere--cloud{left:-30%;top:-30%;background:radial-gradient(ellipse,rgba(54,183,232,.19),transparent 67%)}
.atmosphere--edge{right:-25%;bottom:-45%;background:radial-gradient(ellipse,rgba(61,183,163,.13),transparent 67%)}
.infrastructure-map{position:absolute;width:100%;height:100%;color:var(--color-primary-light)}
.map-grid{color:#456779;opacity:.3}.orbital-lines{stroke:#5289a6;stroke-width:.7;opacity:.18}.network-links{stroke-width:1;opacity:.75}.network-joints{fill:var(--bg-page);stroke:var(--color-primary);stroke-width:1;opacity:.55}
.cloud-zone,.cluster-zone,.server-zone,.telemetry-zone,.topology-zone{opacity:.5}
.cluster-zone{color:#78c8e4}.server-zone{color:#538aa5;opacity:.65}.telemetry-zone{color:var(--color-success);opacity:.45}.topology-zone{opacity:.4}
.infrastructure-map text{fill:currentColor;font:10px var(--font-mono);letter-spacing:2px}.bottom-telemetry{color:#537c94;opacity:.45}.bottom-telemetry text{font-size:9px;letter-spacing:4px}
.signal-packets{stroke-dasharray:5 350;opacity:.6}.signal-packets path:nth-child(2){stroke:var(--color-success);stroke-dasharray:4 420;opacity:.6}
.node-aura{stroke:currentColor;opacity:.25;transform-origin:195px 306px}
@media(prefers-reduced-motion:no-preference){html[data-decorative-motion="true"] .signal-packets{animation:link-flow 28s linear infinite}html[data-decorative-motion="true"] .node-aura{animation:node-orbit 80s linear infinite}}
.map-vignette{position:absolute;inset:0;background:linear-gradient(180deg,rgba(8,13,20,.04),transparent 22%,transparent 78%,rgba(8,13,20,.18)),radial-gradient(ellipse at center,rgba(8,13,20,.48) 12%,transparent 65%)}
@keyframes link-flow{to{stroke-dashoffset:-1420}}@keyframes node-orbit{to{transform:rotate(360deg)}}
@media(max-width:820px){.infrastructure-map{width:175%;left:-38%;opacity:.65}.map-grid{opacity:.4}.map-vignette{background:radial-gradient(ellipse at center,rgba(8,13,20,.58),transparent 76%)}.atmosphere--cloud{top:-5%;left:-30%;width:120vw;height:120vw}}
@media(prefers-reduced-motion:reduce){.signal-packets,.node-aura{animation:none}}
</style>
