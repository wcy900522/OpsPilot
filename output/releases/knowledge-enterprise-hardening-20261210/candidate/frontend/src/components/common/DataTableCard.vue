<template>
  <section class="list-table-card">
    <header v-if="$slots.header" class="list-table-header"><slot name="header" /></header>
    <slot name="filters" />
    <div class="list-table-body"><slot /></div>
    <footer v-if="$slots.footer" class="list-table-footer"><slot name="footer" /></footer>
  </section>
</template>
