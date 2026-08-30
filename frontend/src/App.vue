<script setup>
import HomeView from './views/HomeView.vue'
import ModelInstallationModal from './components/ModelInstallationModal.vue'
</script>

<template>
  <ModelInstallationModal />
  <div class="d-flex flex-column min-vh-100 bg-light text-dark">
    <header class="navbar navbar-dark bg-dark shadow-sm">
      <div class="container-fluid px-4">
        <span class="navbar-brand mb-0 h1">AutoCensoring</span>
      </div>
    </header>

    <main class="flex-grow-1 overflow-hidden">
      <HomeView />
    </main>

    <footer class="border-top bg-white py-3">
      <div class="container text-secondary small">Version 0.1.0</div>
    </footer>
  </div>
</template>
