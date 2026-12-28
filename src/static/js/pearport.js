/* ============================================================
   PearPort — JavaScript (IIFE)
   Glassmorphic UI with custom modals & smooth playback
   ============================================================ */
(function () {
  'use strict';

  var _v = document.body.dataset.version;
  if (_v) console.log('%cPearPort v' + _v, 'font-weight:600');

  // ==================== State ====================
  var state = {
    map: null,
    marker: null,
    drawnItems: new L.FeatureGroup(),
    lineLatLngs: [],
    isDrawingMode: false,
    currentFeature: null,
    theme: 'light',
    currentMapType: 'standard',
    currentTileLayer: null,
    tileLayers: {},
    playback: {
      points: [],
      index: 0,
      isPlaying: false,
      isPaused: false,
      speed: 'walk',
      customSpeedKmh: null,
      animationId: null,
      gpxMarker: null,
      lastTime: 0,
      progress: 0,
      repeat: false,
      forward: true
    },
    device: {
      connected: false,
      rsdData: null
    }
  };

  var platform = document.body.dataset.platform;
  // CARTO serves the Standard map only with an API key
  var cartoKey = document.body.dataset.cartoKey;
  var cartoQuery = cartoKey ? '?key=' + encodeURIComponent(cartoKey) : '';
  var systemDarkQuery = window.matchMedia('(prefers-color-scheme: dark)');

  var orangeIcon = L.icon({
    iconUrl: 'https://raw.githubusercontent.com/pointhi/leaflet-color-markers/master/img/marker-icon-orange.png',
    iconSize: [25, 41], iconAnchor: [12, 41], popupAnchor: [1, -34]
  });

  // ==================== API Layer ====================
  function apiPost(url, data) {
    return fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data || {})
    }).then(function (r) { return r.json(); });
  }

  function apiGet(url) {
    return fetch(url).then(function (r) { return r.json(); });
  }

  // ==================== Toast ====================
  function showToast(message, type) {
    var stack = document.getElementById('toast-stack');
    if (!stack) return;
    var toast = document.createElement('div');
    toast.className = 'gp-toast' + (type ? ' toast-' + type : '');
    toast.textContent = message;
    stack.appendChild(toast);
    setTimeout(function () {
      toast.style.opacity = '0';
      toast.style.transition = 'opacity 0.3s';
      setTimeout(function () { toast.remove(); }, 300);
    }, 4000);
  }

  // ==================== Theme ====================
  function getSystemTheme() {
    return systemDarkQuery.matches ? 'dark' : 'light';
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    state.theme = theme;
    updateFavicon(theme);
    updateSidebarTheme();
  }

  function updateFavicon(theme) {
    var isDark = theme === 'dark';
    // Browser tab favicon
    var faviconEl = document.getElementById('favicon');
    if (faviconEl) {
      faviconEl.href = isDark
        ? faviconEl.href.replace('favicon.svg', 'favicon-dark.svg')
        : faviconEl.href.replace('favicon-dark.svg', 'favicon.svg');
    }
    // Sidebar logo image
    var logoImg = document.getElementById('sidebar-logo-img');
    if (logoImg) {
      logoImg.src = isDark ? logoImg.dataset.srcDark : logoImg.dataset.srcLight;
    }
  }

  function updateSidebarTheme() {
    var sidebar = document.getElementById('sidebar');
    if (!sidebar) return;
    var isDarkMap = (state.currentMapType === 'satellite' || state.currentMapType === 'hybrid');
    if (isDarkMap) {
      sidebar.setAttribute('data-sidebar-dark', 'true');
    } else {
      sidebar.removeAttribute('data-sidebar-dark');
    }
  }

  function applyThemeForMapType() {
    var isDarkMap = (state.currentMapType === 'satellite' || state.currentMapType === 'hybrid');
    if (isDarkMap) {
      applyTheme('dark');
    } else {
      applyTheme(getSystemTheme());
    }
  }

  // ==================== Custom Modal System ====================
  function showModal(opts) {
    var overlay = document.createElement('div');
    overlay.className = 'modal-overlay';

    var panel = document.createElement('div');
    panel.className = 'modal-panel';

    var header = document.createElement('div');
    header.className = 'modal-panel-header';
    var h3 = document.createElement('h3');
    h3.textContent = opts.title || '';
    header.appendChild(h3);
    var closeBtn = document.createElement('button');
    closeBtn.className = 'modal-panel-close';
    closeBtn.innerHTML = '<i class="fa-solid fa-xmark"></i>';
    header.appendChild(closeBtn);
    panel.appendChild(header);

    var body = document.createElement('div');
    body.className = 'modal-panel-body';
    body.innerHTML = opts.body || '';
    panel.appendChild(body);

    if (opts.buttons && opts.buttons.length) {
      var footer = document.createElement('div');
      footer.className = 'modal-panel-footer';
      opts.buttons.forEach(function (b) {
        var btn = document.createElement('button');
        btn.className = 'btn ' + (b.cls || 'btn-secondary');
        btn.textContent = b.text;
        btn.addEventListener('click', function () {
          // Fire callback before close so it can read DOM inputs
          if (b.onClick) b.onClick();
          close();
        });
        footer.appendChild(btn);
      });
      panel.appendChild(footer);
    }

    overlay.appendChild(panel);
    document.body.appendChild(overlay);

    function close() {
      // Blur any focused input before removing — iOS Safari keeps the viewport
      // zoomed if a focused input is removed from the DOM without blurring first
      var focused = overlay.querySelector(':focus');
      if (focused) focused.blur();
      overlay.remove();
      if (opts.onClose) opts.onClose();
    }

    closeBtn.addEventListener('click', close);
    overlay.addEventListener('click', function (e) {
      if (e.target === overlay) close();
    });
    document.addEventListener('keydown', function onEsc(e) {
      if (e.key === 'Escape') {
        document.removeEventListener('keydown', onEsc);
        close();
      }
    });

    return { close: close, body: body, overlay: overlay };
  }

  function showShutdownModal() {
    showModal({
      title: 'Server Shutdown',
      body: '<p>Thank you for using PearPort!</p>'
    });
    navigator.sendBeacon('/exit', JSON.stringify({}));
    setTimeout(function () {
      window.open('', '_self', '');
      window.close();
    }, 500);
  }

  function showDeveloperModeModal(onOk, onCancel) {
    showModal({
      title: 'Developer Mode Required',
      body: '<p>Developer mode is not enabled on this device.</p><p>PearPort will attempt to enable it. Your device will reboot.</p>',
      buttons: [
        { text: 'OK', cls: 'btn-primary', onClick: onOk },
        { text: 'Cancel', cls: 'btn-secondary', onClick: onCancel }
      ]
    });
  }

  function showPairRecordModal() {
    showModal({
      title: 'No Pair Record',
      body: '<p>Pair Record Not Found. Please use a USB cable to create one.</p>',
      buttons: [{ text: 'OK', cls: 'btn-secondary' }]
    });
  }

  function showErrorModal(message) {
    document.getElementById('connectText').textContent = 'Connect';
    document.getElementById('spinner').style.display = 'none';
    showModal({
      title: 'Error',
      body: '<p>' + escapeHtml(message) + '</p>',
      buttons: [{ text: 'Close', cls: 'btn-secondary' }]
    });
  }

  function showCustomSpeedModal() {
    var m = showModal({
      title: 'Custom Speed',
      body: '<input type="number" id="customSpeedInput" placeholder="Enter speed (km/h)" min="1" max="15000" step="1">',
      buttons: [
        { text: 'Save', cls: 'btn-primary', onClick: function () {
          var input = document.getElementById('customSpeedInput');
          var val = input ? parseFloat(input.value) : 0;
          if (val > 0) {
            var clamped = Math.min(val, 15000);
            state.playback.speed = 'custom';
            state.playback.customSpeedKmh = clamped;
            var sel = document.getElementById('speed-select');
            if (sel) sel.value = 'custom';
            showToast('Speed set to ' + clamped + ' km/h', 'success');
            var mb = document.getElementById('mobile-speed-btn');
            if (mb) mb.textContent = String(Math.round(clamped));
          } else {
            // Invalid — revert select
            var sel = document.getElementById('speed-select');
            if (sel) sel.value = state.playback.speed;
          }
        }},
        { text: 'Cancel', cls: 'btn-secondary', onClick: function () {
          var sel = document.getElementById('speed-select');
          if (sel) sel.value = state.playback.speed;
        }}
      ]
    });
    var inp = m.body.querySelector('input');
    if (inp) {
      if (state.playback.customSpeedKmh) {
        inp.value = state.playback.customSpeedKmh;
      }
      inp.addEventListener('keypress', function (e) {
        if (e.key === 'Enter') {
          e.preventDefault();
          var val = parseFloat(inp.value) || 0;
          if (val > 0) {
            var clamped = Math.min(val, 15000);
            state.playback.speed = 'custom';
            state.playback.customSpeedKmh = clamped;
            var sel = document.getElementById('speed-select');
            if (sel) sel.value = 'custom';
            showToast('Speed set to ' + clamped + ' km/h', 'success');
            var mb = document.getElementById('mobile-speed-btn');
            if (mb) mb.textContent = String(Math.round(clamped));
          }
          m.close();
        }
      });
      setTimeout(function () { inp.focus(); }, 50);
    }
  }

  function escapeHtml(str) {
    var div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
  }

  // ==================== Map Init ====================
  function initializeMap() {
    state.map = L.map('map', { keyboard: false, zoomControl: false });

    L.control.zoom({ position: 'bottomright' }).addTo(state.map);

    // Standard — CartoDB Voyager (same in light and dark)
    state.tileLayers.standard = L.tileLayer('https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png' + cartoQuery, {
      attribution: '&copy; OpenStreetMap &copy; CARTO',
      subdomains: 'abcd', maxZoom: 20
    });

    // Hybrid — Stadia Alidade Satellite (imagery with labels)
    state.tileLayers.hybrid = L.tileLayer('https://tiles.stadiamaps.com/tiles/alidade_satellite/{z}/{x}/{y}{r}.{ext}', {
      minZoom: 0, maxZoom: 20, ext: 'jpg',
      attribution: '&copy; Stadia Maps &copy; OpenMapTiles &copy; OpenStreetMap'
    });

    // Satellite — bare Esri World Imagery (no labels)
    state.tileLayers.satellite = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
      attribution: 'Imagery &copy; Esri', maxZoom: 19
    });

    // Default: standard
    state.tileLayers.standard.addTo(state.map);
    state.currentTileLayer = state.tileLayers.standard;

    // Default view: geolocate via IP, fall back to world view
    state.map.setView([30, 0], 3);
    fetch('https://ip-api.com/json/?fields=lat,lon,status')
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (d.status === 'success') state.map.setView([d.lat, d.lon], 5);
      })
      .catch(function () { /* keep fallback view */ });

    state.map.doubleClickZoom.disable();

    // Long-press to place marker
    var longPress = { timer: null, latlng: null, moved: false };
    state.map.on('mousedown', function (e) {
      longPress.moved = false;
      longPress.latlng = e.latlng;
      longPress.timer = setTimeout(function () {
        if (!longPress.moved) handleMapLongPress(longPress.latlng);
      }, 500);
    });
    state.map.on('mousemove', function () { longPress.moved = true; clearTimeout(longPress.timer); });
    state.map.on('mouseup', function () { clearTimeout(longPress.timer); });

    // Touch long-press
    var mapContainer = state.map.getContainer();
    mapContainer.addEventListener('touchstart', function (e) {
      if (e.touches.length !== 1) return;
      longPress.moved = false;
      var touch = e.touches[0];
      var pt = state.map.containerPointToLatLng(
        L.point(touch.clientX - mapContainer.getBoundingClientRect().left,
                touch.clientY - mapContainer.getBoundingClientRect().top)
      );
      longPress.latlng = pt;
      longPress.timer = setTimeout(function () {
        if (!longPress.moved) handleMapLongPress(longPress.latlng);
      }, 500);
    }, { passive: true });
    mapContainer.addEventListener('touchmove', function () { longPress.moved = true; clearTimeout(longPress.timer); }, { passive: true });
    mapContainer.addEventListener('touchend', function () { clearTimeout(longPress.timer); });

    state.map.addLayer(state.drawnItems);

    // Prevent click propagation from floating panels
    ['sidebar', 'map-type-control', 'playback-panel'].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) L.DomEvent.disableClickPropagation(el);
    });
  }

  // ==================== Map Type Control ====================
  var mapTypePreviews = {
    standard: 'https://basemaps.cartocdn.com/rastertiles/voyager/6/33/21@2x.png' + cartoQuery,
    hybrid: 'https://tiles.stadiamaps.com/tiles/alidade_satellite/6/33/21@2x.jpg',
    satellite: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/6/21/33'
  };

  function showMapTypePicker() {
    var types = [
      { value: 'standard', label: 'Standard' },
      { value: 'hybrid', label: 'Hybrid' },
      { value: 'satellite', label: 'Satellite' }
    ];
    var body = '<div class="map-type-picker">';
    types.forEach(function (t) {
      var active = state.currentMapType === t.value ? ' active' : '';
      body += '<button class="map-type-option' + active + '" data-map-type="' + t.value + '">' +
              '<img class="map-type-option-img" src="' + mapTypePreviews[t.value] + '" alt="' + t.label + '">' +
              '<span class="map-type-option-label">' + t.label + '</span>' +
              '</button>';
    });
    body += '</div>';
    var m = showModal({ title: 'Map Type', body: body, buttons: [] });
    setTimeout(function () {
      document.querySelectorAll('.map-type-option').forEach(function (opt) {
        opt.addEventListener('click', function () {
          switchMapType(this.dataset.mapType);
          // Update active state visually
          document.querySelectorAll('.map-type-option').forEach(function (o) {
            o.classList.toggle('active', o.dataset.mapType === state.currentMapType);
          });
          m.close();
        });
      });
    }, 0);
  }

  function switchMapType(type) {
    if (type === state.currentMapType) return;
    state.map.removeLayer(state.currentTileLayer);

    var layer = state.tileLayers[type];
    if (layer) {
      layer.addTo(state.map);
      state.currentTileLayer = layer;
      state.currentMapType = type;
    }

    // Update segmented control
    document.querySelectorAll('.map-type-btn').forEach(function (btn) {
      btn.classList.toggle('active', btn.dataset.type === type);
    });

    // Satellite/Hybrid force full dark mode; Standard follows system
    applyThemeForMapType();
  }

  // ==================== Map Interaction ====================
  function createMarker(latlng) {
    state.marker = L.marker(latlng, { draggable: true }).addTo(state.map);
    state.marker.on('dragend', handleMarkerDragEnd);
    state.marker.on('contextmenu', handleActiveMarkerRightClick);
    return state.marker;
  }

  function handleMapLongPress(latlng) {
    if (!state.marker) createMarker(latlng);
    else state.marker.setLatLng(latlng);
    setCoordinates(latlng.lat, latlng.lng);
  }

  function handleMarkerDragEnd(event) {
    var ll = event.target.getLatLng();
    setCoordinates(ll.lat, ll.lng);
  }

  function setCoordinates(lat, lng) {
    document.getElementById('coordinates').value = lat + ', ' + lng;
    updateButtonStates();
    fetch('/update_location', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ lat: lat, lng: lng })
    }).catch(function (err) { console.error('Error updating location:', err); });
  }

  function handleSearch() {
    var input = document.getElementById('coordinates').value;
    searchLocation(input);
  }

  async function searchLocation(input) {
    var provider = new GeoSearch.OpenStreetMapProvider();
    try {
      var results = await provider.search({ query: input || 'Reykjavik' });
      if (results.length > 0) {
        var x = results[0].x, y = results[0].y;
        if (!state.marker) {
          createMarker(L.latLng(y, x));
        } else {
          state.marker.setLatLng([y, x]);
        }
        state.map.setView([y, x], 13);
        setCoordinates(y, x);
      }
    } catch (err) {
      console.error('Geocoding error:', err);
    }
  }

  // ==================== Device Management ====================
  function populateDeviceList() {
    var deviceDropdown = document.getElementById('device');
    var sudoMsg = document.body.dataset.sudomessage || '';

    apiGet('/list_devices')
      .then(function (data) {
        deviceDropdown.innerHTML = '';
        if (data.error) {
          var opt = document.createElement('option');
          opt.text = 'No devices detected';
          opt.disabled = true;
          deviceDropdown.add(opt);
          deviceDropdown.disabled = true;
          return;
        }
        deviceDropdown.disabled = false;
        Object.keys(data).forEach(function (udid) {
          var connections = data[udid];
          Object.keys(connections).forEach(function (connType) {
            connections[connType].forEach(function (info) {
              var opt = document.createElement('option');
              opt.text = connType + ': ' + info.DeviceName + ' (' + info.DeviceClass + ' - iOS ' + info.ProductVersion + ')';
              opt.value = JSON.stringify(info);
              deviceDropdown.add(opt);
            });
          });
        });
        if (sudoMsg) showToast(sudoMsg, 'warning');
      })
      .catch(function (err) {
        console.error('Error fetching device list:', err);
        deviceDropdown.innerHTML = '<option disabled>Error loading devices</option>';
      });
  }

  function connectDevice() {
    var connectBtn = document.getElementById('connect');
    var connectText = document.getElementById('connectText');
    var spinner = document.getElementById('spinner');
    var deviceDropdown = document.getElementById('device');
    var selectedValue = JSON.parse(deviceDropdown.value);

    connectText.textContent = 'Connecting...';
    spinner.style.display = 'inline-block';
    updateStatusDot('connecting');

    apiPost('/connect_device', {
      udid: selectedValue.Identifier,
      ios_version: selectedValue.ProductVersion,
      connType: selectedValue.ConnectionType,
      wifiState: selectedValue.wifiState
    })
    .then(function (data) {
      if ('developer_mode_required' in data) {
        showDeveloperModeModal(
          function () { continueAfterDeveloperModeRequired(); },
          function () { cancelAfterDeveloperModeRequired(); }
        );
        return;
      }
      if ('Error' in data && data.Error === 'No Pair Record Found') {
        showPairRecordModal();
        resetConnectUI();
        return;
      }
      if ('error' in data) {
        showErrorModal(data.error);
        resetConnectUI();
        return;
      }

      connectText.textContent = 'Connected';
      connectBtn.disabled = true;
      spinner.style.display = 'none';
      deviceDropdown.disabled = true;
      state.device.rsdData = data.rsd_data || null;
      state.device.connected = true;
      updateButtonStates();
      document.getElementById('disconnect').style.display = 'inline-flex';
      updateStatusDot('connected');
    })
    .catch(function (err) {
      console.error('Connect error:', err);
      resetConnectUI();
    });
  }

  function resetConnectUI() {
    document.getElementById('connectText').textContent = 'Connect';
    document.getElementById('spinner').style.display = 'none';
    document.getElementById('connect').disabled = false;
    updateStatusDot('disconnected');
  }

  function disconnectDevice() {
    stopLocation();
    apiPost('/disconnect').catch(function (err) {
      console.error('Disconnect error:', err);
    });

    state.device.rsdData = null;
    state.device.connected = false;
    document.getElementById('set-location').disabled = true;
    document.getElementById('stop-location').disabled = true;
    document.getElementById('device').disabled = false;
    document.getElementById('disconnect').style.display = 'none';
    document.getElementById('connectText').textContent = 'Connect';
    document.getElementById('connect').disabled = false;
    updateStatusDot('disconnected');
  }

  // ==================== Location Controls ====================
  function setLocation() {
    apiPost('/set_location')
      .then(function (data) {
        if (data.error) {
          showToast('Could not set location: ' + data.error, 'error');
          return;
        }
        showToast(data.message || 'Location set', 'success');
        updateStatusDot('spoofing');
      })
      .catch(function (err) { console.error('Error setting location:', err); });
  }

  // Sends the coordinates along: a separate /update_location could arrive too late
  function moveDevice(lat, lng) {
    apiPost('/set_location', { lat: lat, lng: lng })
      .then(function (data) { if (data.error) console.error('Error moving device:', data.error); })
      .catch(function (err) { console.error('Error moving device:', err); });
  }

  function stopLocation() {
    apiPost('/stop_location')
      .then(function (data) {
        showToast(data.message || 'Location stopped');
        if (state.device.connected) updateStatusDot('connected');
      })
      .catch(function (err) { console.error('Error stopping location:', err); });
  }

  // ==================== Track Drawing ====================
  function toggleDrawMode() {
    state.isDrawingMode = !state.isDrawingMode;
    var btn = document.getElementById('tool-draw');
    if (state.isDrawingMode) {
      state.map.on('click', handleMapClick);
      btn.classList.add('active');
      state.map.getContainer().style.cursor = 'crosshair';
    } else {
      state.map.off('click', handleMapClick);
      btn.classList.remove('active');
      state.map.getContainer().style.cursor = '';
    }
  }

  function handleMapClick(event) {
    if (!state.isDrawingMode) return;
    var lat = event.latlng.lat, lng = event.latlng.lng;
    state.lineLatLngs.push([lat, lng]);
    if (state.lineLatLngs.length >= 2) {
      var last = state.lineLatLngs.length - 2;
      calculateRoute(state.lineLatLngs[last], state.lineLatLngs[last + 1]);
    }
    updatePlaybackPanelVisibility();
  }

  function calculateRoute(startPoint, endPoint) {
    var routingControl = L.Routing.control({
      waypoints: [L.latLng(startPoint[0], startPoint[1]), L.latLng(endPoint[0], endPoint[1])],
      routeWhileDragging: false,
      addWaypoints: false,
      lineOptions: { styles: [{ color: '#007AFF', opacity: 1, weight: 4 }], addWaypoints: false },
      router: L.Routing.osrmv1({
        serviceUrl: 'https://routing.openstreetmap.de/routed-foot/route/v1/',
        profile: 'walking'
      }),
      show: false,
      createMarker: function () { return null; }
    }).on('routesfound', function (e) {
      var route = e.routes[0];
      L.polyline(route.coordinates, { color: '#007AFF', weight: 4 }).addTo(state.drawnItems);
      var rawCount = 2;
      state.lineLatLngs.splice(state.lineLatLngs.length - rawCount, rawCount);
      route.coordinates.forEach(function (c) {
        state.lineLatLngs.push([c.lat, c.lng]);
      });
      state.map.removeControl(routingControl);
      updatePlaybackPanelVisibility();
      updateTrackVisual();
    }).addTo(state.map);
  }

  function clearTrack() {
    state.drawnItems.clearLayers();
    state.lineLatLngs = [];
    state.playback.forward = true;
    stopPlayback();
    updatePlaybackPanelVisibility();
  }

  // ==================== Circular Track Detection ====================
  function isTrackCircular() {
    if (state.lineLatLngs.length < 6) return false;
    var first = state.lineLatLngs[0];
    var last = state.lineLatLngs[state.lineLatLngs.length - 1];
    var dist = haversine(first[0], first[1], last[0], last[1]);
    return dist < 0.03;
  }

  function updateTrackVisual() {
    var circular = isTrackCircular();
    var color = circular ? '#34C759' : '#007AFF';
    state.drawnItems.eachLayer(function (layer) {
      if (layer instanceof L.Polyline && !(layer instanceof L.Marker)) {
        layer.setStyle({ color: color });
      }
    });
  }

  // ==================== Smooth Playback ====================
  function getSpeedKmh() {
    var speeds = { walk: 6, run: 12, ride: 20, drive: 50 };
    if (state.playback.speed === 'custom' && state.playback.customSpeedKmh) {
      return state.playback.customSpeedKmh;
    }
    return speeds[state.playback.speed] || speeds.walk;
  }

  function haversine(lat1, lng1, lat2, lng2) {
    var R = 6371;
    var dLat = (lat2 - lat1) * Math.PI / 180;
    var dLng = (lng2 - lng1) * Math.PI / 180;
    var a = 0.5 - Math.cos(dLat) / 2 +
      Math.cos(lat1 * Math.PI / 180) * Math.cos(lat2 * Math.PI / 180) * (1 - Math.cos(dLng)) / 2;
    return R * 2 * Math.asin(Math.sqrt(a));
  }

  function startPlayback() {
    if (state.lineLatLngs.length < 2) {
      showToast('Draw or import a track first', 'warning');
      return;
    }

    var pb = state.playback;

    if (pb.isPaused) {
      // Resume from pause
      pb.isPaused = false;
      pb.isPlaying = true;
      pb.lastTime = 0;
      pb.animationId = requestAnimationFrame(animatePlayback);
      updatePlayButton(true);
      return;
    }

    // Fresh start — direction depends on pb.forward
    pb.points = pb.forward
      ? state.lineLatLngs.slice()
      : state.lineLatLngs.slice().reverse();
    pb.index = 0;
    pb.progress = 0;
    pb.isPlaying = true;
    pb.isPaused = false;
    pb.lastTime = 0;

    var start = pb.points[0];
    if (pb.gpxMarker) {
      pb.gpxMarker.setLatLng(start);
      if (!state.drawnItems.hasLayer(pb.gpxMarker)) {
        pb.gpxMarker.addTo(state.drawnItems);
      }
    } else {
      pb.gpxMarker = L.marker(start, { icon: orangeIcon }).addTo(state.drawnItems);
    }

    setCoordinates(start[0], start[1]);
    moveDevice(start[0], start[1]);

    pb.animationId = requestAnimationFrame(animatePlayback);
    updatePlayButton(true);
  }

  var lastDeviceUpdate = 0;

  function animatePlayback(now) {
    var pb = state.playback;
    if (!pb.isPlaying) return;

    if (pb.lastTime === 0) {
      pb.lastTime = now;
      pb.animationId = requestAnimationFrame(animatePlayback);
      return;
    }

    var dt = (now - pb.lastTime) / 1000;
    pb.lastTime = now;

    if (pb.index >= pb.points.length - 1) {
      finishPlayback();
      return;
    }

    var from = pb.points[pb.index];
    var to = pb.points[pb.index + 1];
    var dist = haversine(from[0], from[1], to[0], to[1]);
    var speedKmh = getSpeedKmh();
    var segmentTime = dist > 0 ? (dist / speedKmh) * 3600 : 0.05;
    segmentTime = Math.max(segmentTime, 0.01);

    pb.progress += dt / segmentTime;

    if (pb.progress >= 1) {
      pb.index++;
      pb.progress = 0;

      if (pb.index >= pb.points.length - 1) {
        var finalPt = pb.points[pb.points.length - 1];
        if (pb.gpxMarker) pb.gpxMarker.setLatLng(finalPt);
        setCoordinates(finalPt[0], finalPt[1]);
        moveDevice(finalPt[0], finalPt[1]);
        finishPlayback();
        return;
      }
    }

    // Interpolate position
    var curFrom = pb.points[pb.index];
    var curTo = pb.points[Math.min(pb.index + 1, pb.points.length - 1)];
    var t = Math.min(pb.progress, 1);
    var lat = curFrom[0] + (curTo[0] - curFrom[0]) * t;
    var lng = curFrom[1] + (curTo[1] - curFrom[1]) * t;

    if (pb.gpxMarker) pb.gpxMarker.setLatLng([lat, lng]);

    // Throttle device updates to ~500ms
    if (now - lastDeviceUpdate > 500) {
      setCoordinates(lat, lng);
      moveDevice(lat, lng);
      lastDeviceUpdate = now;
    }

    var progressEl = document.getElementById('playback-progress');
    if (progressEl) {
      progressEl.textContent = (pb.index + 1) + ' / ' + pb.points.length;
    }

    pb.animationId = requestAnimationFrame(animatePlayback);
  }

  function pausePlayback() {
    var pb = state.playback;
    pb.isPlaying = false;
    pb.isPaused = true;
    if (pb.animationId) cancelAnimationFrame(pb.animationId);
    pb.animationId = null;
    updatePlayButton(false);
  }

  function stopPlayback() {
    var pb = state.playback;
    pb.isPlaying = false;
    pb.isPaused = false;
    pb.lastTime = 0;
    if (pb.animationId) cancelAnimationFrame(pb.animationId);
    pb.animationId = null;
    updatePlayButton(false);
    // Marker stays where it stopped — location persists
  }

  function finishPlayback() {
    var pb = state.playback;

    if (pb.repeat) {
      if (isTrackCircular()) {
        // Circular: seamless loop from start
        pb.index = 0;
        pb.progress = 0;
        pb.lastTime = 0;
        var start = pb.points[0];
        if (pb.gpxMarker) pb.gpxMarker.setLatLng(start);
        pb.animationId = requestAnimationFrame(animatePlayback);
      } else {
        // Non-circular: reverse and walk back like a human
        pb.points.reverse();
        pb.index = 0;
        pb.progress = 0;
        pb.lastTime = 0;
        pb.animationId = requestAnimationFrame(animatePlayback);
      }
      return;
    }

    // No repeat — stop and flip direction for next manual play
    pb.isPlaying = false;
    pb.isPaused = false;
    if (pb.animationId) cancelAnimationFrame(pb.animationId);
    pb.animationId = null;

    // Non-circular: flip direction so next Play walks back
    if (!isTrackCircular()) {
      pb.forward = !pb.forward;
    }

    updatePlayButton(false);
    showToast('Playback complete', 'success');
  }

  function togglePlayback() {
    if (state.playback.isPlaying) {
      pausePlayback();
    } else {
      startPlayback();
    }
  }

  function toggleRepeat() {
    state.playback.repeat = !state.playback.repeat;
    var btn = document.getElementById('playback-repeat');
    if (btn) btn.classList.toggle('active', state.playback.repeat);
  }

  function updatePlayButton(playing) {
    var btn = document.getElementById('playback-play');
    if (!btn) return;
    btn.innerHTML = playing
      ? '<i class="fa-solid fa-pause"></i>'
      : '<i class="fa-solid fa-play"></i>';
    btn.title = playing ? 'Pause' : 'Play';
  }

  function updatePlaybackPanelVisibility() {
    var panel = document.getElementById('playback-panel');
    if (!panel) return;
    panel.hidden = state.lineLatLngs.length < 2;
  }

  // ==================== File I/O ====================
  function importGeoJSON() {
    document.getElementById('file-input').click();
  }

  function handleFileImport(e) {
    var file = e.target.files[0];
    if (!file) return;

    var reader = new FileReader();
    reader.onload = function (ev) {
      try {
        var geojson = JSON.parse(ev.target.result);
        L.geoJSON(geojson, {
          style: function () { return { color: '#007AFF', weight: 4 }; },
          pointToLayer: function (f, latlng) { return L.marker(latlng, { icon: orangeIcon }); },
          onEachFeature: onEachFeature
        }).addTo(state.drawnItems);

        if (state.drawnItems.getLayers().length > 0) {
          state.map.fitBounds(state.drawnItems.getBounds(), { padding: [50, 50] });
        }

        updatePlaybackPanelVisibility();
        updateTrackVisual();
        showToast('File imported', 'success');
      } catch (err) {
        showToast('Invalid GeoJSON file', 'error');
        console.error('Import error:', err);
      }
    };
    reader.readAsText(file);
    e.target.value = '';
  }

  function exportGeoJSON() {
    var data = leafletToGeoJSON();
    if (!data.features || !data.features.length) {
      showToast('Nothing to export', 'warning');
      return;
    }
    showModal({
      title: 'Export GeoJSON',
      body: '<input type="text" id="exportFilenameInput" placeholder="Filename" value="map_data" spellcheck="false" autocomplete="off">',
      buttons: [
        { text: 'Cancel', cls: 'btn-secondary' },
        { text: 'Export', cls: 'btn-primary', onClick: function () {
          var input = document.getElementById('exportFilenameInput');
          var name = (input && input.value.trim()) || 'map_data';
          if (!name.endsWith('.geojson')) name += '.geojson';
          downloadGeoJSON(data, name);
        }}
      ]
    });
    var inp = document.getElementById('exportFilenameInput');
    if (inp) { inp.select(); inp.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); var btns = document.querySelectorAll('.modal-panel-footer .btn-primary'); if (btns.length) btns[btns.length - 1].click(); } }); }
  }

  function leafletToGeoJSON() {
    var geojson = { type: 'FeatureCollection', features: [] };
    if (state.map.hasLayer(state.drawnItems)) {
      state.drawnItems.eachLayer(function (layer) {
        if (layer instanceof L.Marker) {
          var props = layer.feature ? layer.feature.properties : {};
          geojson.features.push({
            type: 'Feature',
            geometry: { type: 'Point', coordinates: [layer.getLatLng().lng, layer.getLatLng().lat] },
            properties: props
          });
        } else if (layer instanceof L.Polyline) {
          geojson.features.push({
            type: 'Feature',
            geometry: {
              type: 'LineString',
              coordinates: layer.getLatLngs().map(function (c) { return [c.lng, c.lat]; })
            },
            properties: {}
          });
        }
      });
    }
    return geojson;
  }

  function downloadGeoJSON(data, filename) {
    var blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }

  function onEachFeature(feature, layer) {
    state.drawnItems.addLayer(layer);
    if (layer instanceof L.Polyline) {
      layer.getLatLngs().forEach(function (ll) {
        state.lineLatLngs.push([ll.lat, ll.lng]);
      });
    }
    layer.bindPopup(generatePopupContent(feature.properties));
    layer.on('click', handleMarkerClick);
    layer.on('contextmenu', function (event) {
      handleMarkerRightClick(event, feature);
    });
  }

  // ==================== UI Utilities ====================
  function generatePopupContent(properties) {
    if (!properties) return '';
    var content = '';
    for (var key in properties) {
      content = '<h4 style="text-align:center;">' + escapeHtml(properties.name || '') + '</h4>';
      content += '<p><strong>' + escapeHtml(key) + ':</strong><br>' + escapeHtml(String(properties[key])) + '</p>';
      var coordsEl = document.getElementById('coordinates');
      if (coordsEl) content += '<p><strong>Coordinates:</strong><br>' + escapeHtml(coordsEl.value) + '</p>';
    }
    return content;
  }

  function generateEditPopupContent(properties) {
    var content = '<h3>Edit Marker</h3>';
    content += '<label for="name"><strong>Name:</strong></label><br>';
    content += '<input type="text" id="name" value="' + escapeHtml(properties.name || '') + '"><br>';
    content += '<br><label for="description"><strong>Description:</strong></label><br>';
    content += '<textarea id="description" rows="2">' + escapeHtml(properties.description || '') + '</textarea><br>';
    return '<div class="custom-popup-content">' + content + '</div>';
  }

  function handleMarkerRightClick(event) {
    L.DomEvent.stopPropagation(event);
    var popup = L.popup();
    popup.setLatLng(event.latlng);
    state.currentFeature = event.target.feature;
    if (event.target && event.target.feature && event.target.feature.properties) {
      var content = generateEditPopupContent(event.target.feature.properties);
      content += '<div style="text-align:center;margin-top:8px;"><button type="button" class="btn btn-primary" onclick="window._gpSaveChanges()">Save</button></div>';
      popup.setContent(content);
      popup.openOn(state.map);
    }
  }

  function handleActiveMarkerRightClick(event) {
    L.DomEvent.stopPropagation(event);
    var popup = L.popup();
    popup.setLatLng(event.latlng);
    var content = generateEditPopupContent({ name: '', description: '' });
    content += '<div style="text-align:center;margin-top:8px;"><button type="button" class="btn btn-primary" onclick="window._gpSaveActiveMarker()">Save</button></div>';
    popup.setContent(content);
    popup.openOn(state.map);
  }

  function handleMarkerClick(event) {
    var feature = event.target.feature;
    var coords = event.latlng;
    setCoordinates(coords.lat, coords.lng);
    var popup = L.popup().setLatLng(coords).setContent(generatePopupContent(feature.properties));
    state.map.openPopup(popup);
  }

  window._gpSaveChanges = function () {
    var nameInput = document.getElementById('name');
    var descInput = document.getElementById('description');
    if (!nameInput || !descInput || !state.currentFeature) return;
    state.currentFeature.properties.name = nameInput.value;
    state.currentFeature.properties.description = descInput.value;
    if (state.marker) state.marker.setPopupContent(generatePopupContent(state.currentFeature.properties));
    state.map.closePopup();
  };

  window._gpSaveActiveMarker = function () {
    var nameInput = document.getElementById('name');
    var descInput = document.getElementById('description');
    if (!nameInput || !descInput || !state.marker) return;
    var newFeature = {
      type: 'Feature',
      geometry: { type: 'Point', coordinates: [state.marker.getLatLng().lng, state.marker.getLatLng().lat] },
      properties: { name: nameInput.value, description: descInput.value }
    };
    L.geoJSON(newFeature, {
      pointToLayer: function (f, ll) { return L.marker(ll, { icon: orangeIcon }); },
      onEachFeature: onEachFeature
    }).addTo(state.drawnItems);
    state.map.closePopup();
  };

  function updateButtonStates() {
    var coords = document.getElementById('coordinates');
    var setBtn = document.getElementById('set-location');
    var stopBtn = document.getElementById('stop-location');
    var hasDevice = state.device.connected && state.device.rsdData;
    var hasCoords = coords && coords.value.trim() !== '';
    if (setBtn) setBtn.disabled = !(hasDevice && hasCoords);
    if (stopBtn) stopBtn.disabled = !hasDevice;
  }

  function updateStatusDot(status) {
    var dot = document.getElementById('status-dot');
    var label = document.getElementById('status-label');
    if (!dot) return;
    dot.className = 'status-dot';
    if (status === 'connected') {
      dot.classList.add('connected');
      if (label) label.textContent = 'Connected';
    } else if (status === 'connecting') {
      dot.classList.add('connecting');
      if (label) label.textContent = 'Connecting...';
    } else if (status === 'spoofing') {
      dot.classList.add('spoofing');
      if (label) label.textContent = 'Spoofing';
    } else {
      if (label) label.textContent = 'Disconnected';
    }
  }

  function handleKeyDown(event) {
    if (event.target.tagName === 'INPUT' || event.target.tagName === 'TEXTAREA' || event.target.tagName === 'SELECT') return;
    if (!state.marker) return;
    var stepSize = 0.0001;
    var ll = state.marker.getLatLng();
    var newLL;
    switch (event.key) {
      case 'ArrowUp': newLL = [ll.lat + stepSize, ll.lng]; break;
      case 'ArrowDown': newLL = [ll.lat - stepSize, ll.lng]; break;
      case 'ArrowLeft': newLL = [ll.lat, ll.lng - stepSize]; break;
      case 'ArrowRight': newLL = [ll.lat, ll.lng + stepSize]; break;
      default: return;
    }
    state.marker.setLatLng(newLL);
    setCoordinates(newLL[0], newLL[1]);
    moveDevice(newLL[0], newLL[1]);
    event.preventDefault();
  }

  function continueAfterDeveloperModeRequired() {
    var selectedValue = JSON.parse(document.getElementById('device').value);
    var connectText = document.getElementById('connectText');
    var spinner = document.getElementById('spinner');
    connectText.textContent = 'Enabling Developer Mode';
    spinner.style.display = 'inline-block';

    apiPost('/enable_developer_mode', { udid: selectedValue.Identifier })
      .then(function (data) {
        if (data.success) {
          connectDevice();
        } else if (data.error) {
          showErrorModal(data.error);
        }
      })
      .catch(function () { showErrorModal('Error enabling developer mode.'); });
  }

  function cancelAfterDeveloperModeRequired() {
    document.getElementById('connectText').textContent = 'Connect';
    document.getElementById('spinner').style.display = 'none';
  }

  function toggleSidebar() {
    var sidebar = document.getElementById('sidebar');
    if (sidebar) sidebar.classList.toggle('open');
  }

  function closeSidebar() {
    var sidebar = document.getElementById('sidebar');
    if (sidebar) sidebar.classList.remove('open');
  }

  // ==================== Mobile Sheet ====================
  var mobileSheet = {
    active: false,
    snap: 0,
    cleanups: [],
    playbackOriginalParent: null,
    playbackOriginalHTML: null
  };

  function getSpeedLabel(speed) {
    var labels = { walk: '6', run: '12', ride: '20', drive: '50' };
    if (speed === 'custom' && state.playback.customSpeedKmh) return String(Math.round(state.playback.customSpeedKmh));
    return labels[speed] || '6';
  }

  function showMobileSpeedPicker() {
    var speeds = [
      { value: 'walk', label: 'Walk (6 km/h)' },
      { value: 'run', label: 'Run (12 km/h)' },
      { value: 'ride', label: 'Ride (20 km/h)' },
      { value: 'drive', label: 'Drive (50 km/h)' },
      { value: 'custom', label: 'Custom…' }
    ];
    var body = '';
    speeds.forEach(function (s) {
      var active = state.playback.speed === s.value ? ' btn-primary' : ' btn-secondary';
      body += '<button class="btn' + active + '" style="width:100%;margin-bottom:6px" data-speed="' + s.value + '">' + s.label + '</button>';
    });
    showModal({ title: 'Speed', body: body, buttons: [] });
    setTimeout(function () {
      document.querySelectorAll('.modal-panel-body [data-speed]').forEach(function (btn) {
        btn.addEventListener('click', function () {
          var val = this.dataset.speed;
          if (val === 'custom') {
            document.querySelector('.modal-overlay').remove();
            showCustomSpeedModal();
          } else {
            state.playback.speed = val;
            state.playback.customSpeedKmh = null;
            var sel = document.getElementById('speed-select');
            if (sel) sel.value = val;
            var mb = document.getElementById('mobile-speed-btn');
            if (mb) mb.textContent = getSpeedLabel(val);
            document.querySelector('.modal-overlay').remove();
          }
        });
      });
    }, 0);
  }

  function activateMobileSheet() {
    if (mobileSheet.active) return;
    mobileSheet.active = true;

    var sidebar = document.getElementById('sidebar');
    if (!sidebar) return;

    var sections = sidebar.querySelectorAll('.sidebar-section');
    var sheet = { startY: 0, startOffset: 0, dragging: false, velocity: 0, lastY: 0, lastTime: 0, committed: false };

    function measureSnaps() {
      var sidebarH = sidebar.scrollHeight;
      var header = sidebar.querySelector('.sidebar-header');
      var handle = sidebar.querySelector('.sidebar-handle');
      var topChrome = (handle ? handle.offsetHeight : 0) + (header ? header.offsetHeight : 0);

      var cumHeight = topChrome;
      var offsets = [];
      for (var i = 0; i < sections.length; i++) {
        cumHeight += sections[i].offsetHeight;
        offsets.push(sidebarH - cumHeight);
      }
      offsets.push(0); // full open
      return offsets;
    }

    function applySnap(index, animate) {
      var offsets = measureSnaps();
      var idx = Math.max(0, Math.min(index, offsets.length - 1));
      mobileSheet.snap = idx;
      if (animate) {
        sidebar.classList.add('sheet-animating');
        sidebar.addEventListener('transitionend', function handler() {
          sidebar.classList.remove('sheet-animating');
          sidebar.removeEventListener('transitionend', handler);
        });
      } else {
        sidebar.classList.remove('sheet-animating');
      }
      sidebar.style.transform = 'translateY(' + offsets[idx] + 'px)';
    }

    function getTranslateY() {
      var m = window.getComputedStyle(sidebar).transform;
      if (m && m !== 'none') {
        var parts = m.split(',');
        return parseFloat(parts[parts.length - 1]) || 0;
      }
      return 0;
    }

    function isFocusedInput() {
      var active = document.activeElement;
      if (!active) return false;
      var tag = active.tagName;
      return (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') && sidebar.contains(active);
    }

    var DRAG_THRESHOLD = 4;
    var VELOCITY_WINDOW = 80; // ms — rolling window for velocity calculation
    var velocitySamples = [];

    function getPointerY(e) {
      if (e.touches && e.touches.length) return e.touches[0].clientY;
      return e.clientY;
    }

    function recordSample(y) {
      var now = Date.now();
      velocitySamples.push({ y: y, t: now });
      // Keep only samples within the window
      while (velocitySamples.length > 0 && now - velocitySamples[0].t > VELOCITY_WINDOW) {
        velocitySamples.shift();
      }
    }

    function computeVelocity() {
      if (velocitySamples.length < 2) return 0;
      var first = velocitySamples[0];
      var last = velocitySamples[velocitySamples.length - 1];
      var dt = last.t - first.t;
      if (dt <= 0) return 0;
      return (last.y - first.y) / dt; // px/ms
    }

    function onPointerDown(e) {
      if (isFocusedInput()) return;
      var offsets = measureSnaps();
      sheet.startY = getPointerY(e);
      sheet.startOffset = offsets[mobileSheet.snap] || 0;
      sheet.dragging = true;
      sheet.committed = false;
      velocitySamples = [];
      recordSample(sheet.startY);
    }

    function onPointerMove(e) {
      if (!sheet.dragging) return;
      // Mouse: bail if button was released outside window
      if (e.type === 'mousemove' && typeof e.buttons === 'number' && e.buttons === 0) {
        sheet.dragging = false;
        sheet.committed = false;
        return;
      }
      var y = getPointerY(e);
      var dy = y - sheet.startY;

      if (!sheet.committed) {
        if (Math.abs(dy) < DRAG_THRESHOLD) return;
        sheet.committed = true;
        sidebar.classList.remove('sheet-animating');
        if (e.cancelable) e.preventDefault();
      }

      recordSample(y);

      var newOffset = sheet.startOffset + dy;
      var offsets = measureSnaps();
      var maxOffset = offsets[0] || 0;
      if (newOffset < 0) {
        newOffset = newOffset * 0.3;
      } else if (newOffset > maxOffset) {
        newOffset = maxOffset + (newOffset - maxOffset) * 0.3;
      }
      sidebar.style.transform = 'translateY(' + newOffset + 'px)';
      if (e.cancelable) e.preventDefault();
    }

    function onPointerUp() {
      if (!sheet.dragging) return;
      sheet.dragging = false;
      if (!sheet.committed) return;

      var currentY = getTranslateY();
      var offsets = measureSnaps();
      var v = computeVelocity(); // px/ms, positive = downward

      // Projected position: current + momentum (deceleration over ~300ms)
      var projected = currentY + v * 300;

      // Find snap nearest to the projected position
      var target = 0;
      var minDist = Infinity;
      for (var i = 0; i < offsets.length; i++) {
        var dist = Math.abs(projected - offsets[i]);
        if (dist < minDist) { minDist = dist; target = i; }
      }

      applySnap(target, true);
    }

    // Touch events
    sidebar.addEventListener('touchstart', onPointerDown, { passive: true });
    sidebar.addEventListener('touchmove', onPointerMove, { passive: false });
    sidebar.addEventListener('touchend', onPointerUp);

    // Mouse events (desktop resized to mobile width)
    sidebar.addEventListener('mousedown', onPointerDown);
    document.addEventListener('mousemove', onPointerMove);
    document.addEventListener('mouseup', onPointerUp);
    // Safety: cancel drag if window loses focus
    window.addEventListener('blur', function () {
      if (sheet.dragging) { sheet.dragging = false; sheet.committed = false; }
    });

    mobileSheet.cleanups.push(function () {
      sidebar.removeEventListener('touchstart', onPointerDown);
      sidebar.removeEventListener('touchmove', onPointerMove);
      sidebar.removeEventListener('touchend', onPointerUp);
      sidebar.removeEventListener('mousedown', onPointerDown);
      document.removeEventListener('mousemove', onPointerMove);
      document.removeEventListener('mouseup', onPointerUp);
    });

    // --- Restructure playback panel into islands ---
    var panel = document.getElementById('playback-panel');
    if (panel) {
      mobileSheet.playbackOriginalParent = panel.parentNode;
      mobileSheet.playbackOriginalHTML = panel.innerHTML;

      var playBtn = document.getElementById('playback-play');
      var stopBtn = document.getElementById('playback-stop');
      var repeatBtn = document.getElementById('playback-repeat');
      var speedSel = document.getElementById('speed-select');

      var controlsIsland = document.createElement('div');
      controlsIsland.className = 'playback-island';
      controlsIsland.appendChild(playBtn);
      controlsIsland.appendChild(stopBtn);

      var speedIsland = document.createElement('div');
      speedIsland.className = 'playback-island playback-island-single';
      var speedBtn = document.createElement('button');
      speedBtn.className = 'mobile-speed-btn';
      speedBtn.id = 'mobile-speed-btn';
      speedBtn.title = 'Speed';
      speedBtn.textContent = getSpeedLabel(state.playback.speed);
      speedBtn.addEventListener('click', showMobileSpeedPicker);
      speedIsland.appendChild(speedBtn);

      var repeatIsland = document.createElement('div');
      repeatIsland.className = 'playback-island playback-island-single';
      repeatIsland.appendChild(repeatBtn);

      while (panel.firstChild) panel.removeChild(panel.firstChild);
      panel.appendChild(repeatIsland);
      panel.appendChild(speedIsland);
      panel.appendChild(controlsIsland);
      speedSel.style.display = 'none';
      panel.appendChild(speedSel);

      // Reparent into sidebar
      sidebar.insertBefore(panel, sidebar.firstChild);
    }

    // Map type control is handled purely by CSS on mobile (hides segmented, shows trigger)

    // Initial snap
    applySnap(mobileSheet.snap, false);

    function onResize() {
      var mobile = window.matchMedia('(max-width: 767px)').matches;
      if (mobile) {
        applySnap(mobileSheet.snap, false);
      } else {
        deactivateMobileSheet();
      }
    }
    window.addEventListener('resize', onResize);
    mobileSheet.cleanups.push(function () {
      window.removeEventListener('resize', onResize);
    });
  }

  function deactivateMobileSheet() {
    if (!mobileSheet.active) return;
    mobileSheet.active = false;

    // Run all cleanup functions
    mobileSheet.cleanups.forEach(function (fn) { fn(); });
    mobileSheet.cleanups = [];

    var sidebar = document.getElementById('sidebar');
    if (sidebar) {
      sidebar.classList.remove('sheet-animating');
      sidebar.style.transform = '';
    }

    // Restore playback panel to original location and structure
    var panel = document.getElementById('playback-panel');
    if (panel && mobileSheet.playbackOriginalParent && mobileSheet.playbackOriginalHTML) {
      mobileSheet.playbackOriginalParent.appendChild(panel);
      panel.innerHTML = mobileSheet.playbackOriginalHTML;
      var speedSel = document.getElementById('speed-select');
      if (speedSel) speedSel.style.display = '';

      // Re-bind playback event listeners
      var playBtn = document.getElementById('playback-play');
      if (playBtn) playBtn.addEventListener('click', togglePlayback);
      var stopPbBtn = document.getElementById('playback-stop');
      if (stopPbBtn) stopPbBtn.addEventListener('click', stopPlayback);
      var repeatBtn = document.getElementById('playback-repeat');
      if (repeatBtn) repeatBtn.addEventListener('click', toggleRepeat);
      if (speedSel) {
        speedSel.addEventListener('change', function () {
          if (this.value === 'custom') {
            showCustomSpeedModal();
          } else {
            state.playback.speed = this.value;
            state.playback.customSpeedKmh = null;
          }
        });
      }
    }

    mobileSheet.playbackOriginalParent = null;
    mobileSheet.playbackOriginalHTML = null;
    mobileSheet.snap = 0;
  }

  function initMobileSheet() {
    var mq = window.matchMedia('(max-width: 767px)');

    // Map type trigger — opens a picker modal on mobile
    var trigger = document.getElementById('map-type-trigger');
    if (trigger) {
      trigger.addEventListener('click', function (e) {
        if (!mq.matches) return;
        e.stopPropagation();
        showMapTypePicker();
      });
    }

    if (mq.matches) activateMobileSheet();

    mq.addEventListener('change', function (e) {
      if (e.matches) {
        activateMobileSheet();
      } else {
        deactivateMobileSheet();
      }
    });
  }

  // ==================== Initialization ====================
  document.addEventListener('DOMContentLoaded', function () {
    // Apply system theme (standard map default)
    applyTheme(getSystemTheme());
    systemDarkQuery.addEventListener('change', function () {
      // Only follow system when on standard map
      if (state.currentMapType === 'standard') {
        applyTheme(getSystemTheme());
      }
    });

    initializeMap();

    // Clear any browser-cached input values
    var coordsInit = document.getElementById('coordinates');
    if (coordsInit) coordsInit.value = '';

    populateDeviceList();
    updateButtonStates();

    document.addEventListener('keydown', handleKeyDown);

    var searchBtn = document.getElementById('search');
    if (searchBtn) searchBtn.addEventListener('click', handleSearch);

    var coordsInput = document.getElementById('coordinates');
    if (coordsInput) {
      coordsInput.addEventListener('input', updateButtonStates);
      coordsInput.addEventListener('keypress', function (e) {
        if (e.key === 'Enter') {
          e.preventDefault();
          coordsInput.blur();
          handleSearch();
        }
      });
    }

    // Sidebar toggle (desktop fallback)
    var sidebarToggle = document.getElementById('sidebar-toggle');
    if (sidebarToggle) sidebarToggle.addEventListener('click', toggleSidebar);

    var sidebarClose = document.getElementById('sidebar-close');
    if (sidebarClose) sidebarClose.addEventListener('click', closeSidebar);

    // Mobile sheet
    initMobileSheet();

    // Device buttons
    var refreshBtn = document.getElementById('btn-refresh');
    if (refreshBtn) refreshBtn.addEventListener('click', populateDeviceList);

    var connectBtn = document.getElementById('connect');
    if (connectBtn) connectBtn.addEventListener('click', connectDevice);

    var disconnectBtn = document.getElementById('disconnect');
    if (disconnectBtn) disconnectBtn.addEventListener('click', disconnectDevice);

    // Location buttons
    var setLocBtn = document.getElementById('set-location');
    if (setLocBtn) setLocBtn.addEventListener('click', setLocation);

    var stopLocBtn = document.getElementById('stop-location');
    if (stopLocBtn) stopLocBtn.addEventListener('click', stopLocation);

    // Map type control
    document.querySelectorAll('.map-type-btn').forEach(function (btn) {
      btn.addEventListener('click', function () {
        switchMapType(this.dataset.type);
      });
    });

    // Track tools (now in sidebar footer)
    var drawBtn = document.getElementById('tool-draw');
    if (drawBtn) drawBtn.addEventListener('click', toggleDrawMode);

    var importBtn = document.getElementById('tool-import');
    if (importBtn) importBtn.addEventListener('click', importGeoJSON);

    var exportBtn = document.getElementById('tool-export');
    if (exportBtn) exportBtn.addEventListener('click', exportGeoJSON);

    var clearBtn = document.getElementById('tool-clear');
    if (clearBtn) clearBtn.addEventListener('click', clearTrack);

    // File input
    var fileInput = document.getElementById('file-input');
    if (fileInput) fileInput.addEventListener('change', handleFileImport);

    // Playback controls
    var playBtn = document.getElementById('playback-play');
    if (playBtn) playBtn.addEventListener('click', togglePlayback);

    var stopPbBtn = document.getElementById('playback-stop');
    if (stopPbBtn) stopPbBtn.addEventListener('click', stopPlayback);

    var repeatBtn = document.getElementById('playback-repeat');
    if (repeatBtn) repeatBtn.addEventListener('click', toggleRepeat);

    var speedSelect = document.getElementById('speed-select');
    if (speedSelect) {
      speedSelect.addEventListener('change', function () {
        if (this.value === 'custom') {
          showCustomSpeedModal();
          // Don't reset — modal callbacks handle updating/reverting
        } else {
          state.playback.speed = this.value;
          state.playback.customSpeedKmh = null;
        }
      });
    }
  });

})();
