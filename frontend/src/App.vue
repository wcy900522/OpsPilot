<template>
  <div class="app-layout">
    <router-view />
  </div>
</template>

<style lang="less">
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

html, body {
  background: var(--bg-page);
  margin: 0;
  padding: 0;
  height: 100%;
}

.app-layout {
  min-height: 100dvh;
  background: var(--bg-page);
  display: flex;
  flex-direction: column;
}
</style>
