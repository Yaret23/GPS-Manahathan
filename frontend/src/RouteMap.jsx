import { useEffect, useRef, useState } from 'react'
import {
  MapContainer,
  TileLayer,
  Marker,
  Polyline,
  Polygon,
  useMap,
  useMapEvents,
} from 'react-leaflet'
import axios from 'axios'
import 'leaflet/dist/leaflet.css'
import {
  AlertTriangle,
  Bike,
  Bus,
  Car,
  Clock,
  DollarSign,
  Fuel,
  MapPin,
  Menu,
  Navigation,
  Play,
  RotateCcw,
  Search,
  ShieldAlert,
  Square,
  Truck,
} from 'lucide-react'

const VEHICLES = {
  auto: { label: 'Auto', icon: Car, liters: 7.5 },
  moto: { label: 'Moto', icon: Bike, liters: 3.2 },
  camion: { label: 'Bus', icon: Bus, liters: 18 },
  camioneta: { label: 'Carga', icon: Truck, liters: 16 },
}

function ClickHandler({ onSelect, drawingZone, onAddZonePoint }) {
  useMapEvents({
    click(e) {
      const point = {
        lat: e.latlng.lat,
        lng: e.latlng.lng,
        name: `${e.latlng.lat.toFixed(6)}, ${e.latlng.lng.toFixed(6)}`,
      }

      if (drawingZone) {
        onAddZonePoint(point)
      } else {
        onSelect(point)
      }
    },
  })

  return null
}

function FitRoute({ route }) {
  const map = useMap()

  useEffect(() => {
    if (!route.length) return
    map.fitBounds(route, { padding: [80, 80] })
  }, [route, map])

  return null
}

export default function RouteMap() {
  const [origin, setOrigin] = useState(null)
  const [destination, setDestination] = useState(null)
  const [originSearch, setOriginSearch] = useState('')
  const [destinationSearch, setDestinationSearch] = useState('')
  const [vehicleType, setVehicleType] = useState('auto')
  const [fuelPrice, setFuelPrice] = useState(24.5)

  const [route, setRoute] = useState([])
  const [routeInfo, setRouteInfo] = useState(null)
  const [loading, setLoading] = useState(false)

  const [drawingZone, setDrawingZone] = useState(false)
  const [currentZone, setCurrentZone] = useState([])
  const [redZones, setRedZones] = useState([])

  const [currentPosition, setCurrentPosition] = useState(null)
  const [navigating, setNavigating] = useState(false)
  const navigationRef = useRef(null)

  const handleSelect = (coords) => {
    if (!origin) {
      setOrigin(coords)
      setOriginSearch(coords.name)
    } else if (!destination) {
      setDestination(coords)
      setDestinationSearch(coords.name)
    }
  }

  const searchPlace = async (query, type) => {
    if (!query.trim()) return

    const response = await axios.get('https://nominatim.openstreetmap.org/search', {
      params: {
        q: query,
        format: 'json',
        limit: 1,
        countrycodes: 'mx',
      },
    })

    if (!response.data.length) {
      alert('No se encontró el lugar')
      return
    }

    const place = response.data[0]
    const coords = {
      lat: Number(place.lat),
      lng: Number(place.lon),
      name: place.display_name,
    }

    if (type === 'origin') {
      setOrigin(coords)
      setOriginSearch(place.display_name)
    } else {
      setDestination(coords)
      setDestinationSearch(place.display_name)
    }
  }

  const calculateRoute = async (customOrigin = null, customZones = null) => {
  const startPoint = customOrigin || origin
  const zonesToSend = customZones || redZones

  if (!startPoint || !destination) {
    alert('Selecciona origen y destino')
    return
  }

  try {
    setLoading(true)

    const response = await axios.post('https://gps-manhattan-backend.onrender.com/calculate-route', {
      origin: startPoint,
      destination,
      vehicle_type: vehicleType,
      liters_per_100km: VEHICLES[vehicleType].liters,
      fuel_price: Number(fuelPrice),
      operator_cost_per_hour: 80,
      red_zones: zonesToSend.map((zone) => ({
        polygon: zone.points,
      })),
    })

    const optimizedRoute = response.data.route

    const coordinates = optimizedRoute.geometry.coordinates.map(
      ([lng, lat]) => [lat, lng]
    )

    setRoute(coordinates)
    setRouteInfo(optimizedRoute.analysis)
  } catch (error) {
    console.error(error)
    alert('No se pudo calcular la ruta')
  } finally {
    setLoading(false)
  }
}

  const addZonePoint = (point) => {
    setCurrentZone((prev) => [...prev, point])
  }

  const finishRedZone = async () => {
  if (currentZone.length < 3) {
    alert('Marca al menos 3 puntos para formar una zona roja')
    return
  }

  const newZone = {
    id: Date.now(),
    points: currentZone,
  }

  const updatedZones = [...redZones, newZone]

  setRedZones(updatedZones)
  setCurrentZone([])
  setDrawingZone(false)

  if (route.length > 0 && destination) {
    await calculateRoute(currentPosition || origin, updatedZones)
  }
}

  const startNavigation = () => {
  if (!route.length) return

  setNavigating(true)

  let index = 0

  navigationRef.current = setInterval(() => {
    if (index >= route.length - 1) {
      const lastPoint = route[route.length - 1]

      setCurrentPosition({
        lat: lastPoint[0],
        lng: lastPoint[1],
        name: 'Destino alcanzado',
      })

      clearInterval(navigationRef.current)
      setNavigating(false)

      alert('Has llegado a tu destino')
      return
    }

    const position = {
      lat: route[index][0],
      lng: route[index][1],
      name: 'Posición actual',
    }

    setCurrentPosition(position)

    if (index > 0 && index % 40 === 0) {
      calculateRoute(position)
    }

    index += 5

    if (index >= route.length) {
      index = route.length - 1
    }
  }, 600)
}

  const stopNavigation = () => {
    clearInterval(navigationRef.current)
    setNavigating(false)
  }

  const resetAll = () => {
    clearInterval(navigationRef.current)
    setOrigin(null)
    setDestination(null)
    setOriginSearch('')
    setDestinationSearch('')
    setRoute([])
    setRouteInfo(null)
    setCurrentPosition(null)
    setNavigating(false)
    setCurrentZone([])
    setRedZones([])
    setDrawingZone(false)
  }

  const d = routeInfo?.dimensions

  return (
  <div style={styles.page}>
    <aside style={styles.sidebar}>
      <div style={styles.header}>
        <Menu size={28} />
        <div>
          <h2 style={styles.title}>Ruta Morada GPS</h2>
          <p style={styles.subtitle}>
            Optimización tipo Waze con zonas evitadas
          </p>
        </div>
      </div>

      <div style={styles.vehicleTabs}>
        {Object.entries(VEHICLES).map(([key, vehicle]) => {
          const Icon = vehicle.icon
          return (
            <button
              key={key}
              onClick={() => setVehicleType(key)}
              style={{
                ...styles.vehicleButton,
                background: vehicleType === key ? '#7c3aed' : '#f3e8ff',
                color: vehicleType === key ? 'white' : '#6d28d9',
              }}
            >
              <Icon size={22} />
              <span>{vehicle.label}</span>
            </button>
          )
        })}
      </div>

      <div style={styles.searchBox}>
        <MapPin size={20} color="#7c3aed" />
        <input
          style={styles.input}
          placeholder="Origen"
          value={originSearch}
          onChange={(e) => setOriginSearch(e.target.value)}
          onKeyDown={(e) =>
            e.key === 'Enter' && searchPlace(originSearch, 'origin')
          }
        />
        <button
          style={styles.iconButton}
          onClick={() => searchPlace(originSearch, 'origin')}
        >
          <Search size={18} />
        </button>
      </div>

      <div style={styles.searchBox}>
        <Navigation size={20} color="#c026d3" />
        <input
          style={styles.input}
          placeholder="Destino"
          value={destinationSearch}
          onChange={(e) => setDestinationSearch(e.target.value)}
          onKeyDown={(e) =>
            e.key === 'Enter' &&
            searchPlace(destinationSearch, 'destination')
          }
        />
        <button
          style={styles.iconButton}
          onClick={() => searchPlace(destinationSearch, 'destination')}
        >
          <Search size={18} />
        </button>
      </div>

      <label style={styles.label}>Precio de combustible</label>
      <input
        style={styles.inputFull}
        type="number"
        value={fuelPrice}
        onChange={(e) => setFuelPrice(e.target.value)}
      />

      <button
        style={styles.mainButton}
        onClick={() => calculateRoute()}
        disabled={loading}
      >
        {loading ? 'Calculando ruta...' : 'Calcular ruta óptima'}
      </button>

      <button
        style={drawingZone ? styles.dangerActiveButton : styles.dangerButton}
        onClick={() => setDrawingZone((prev) => !prev)}
      >
        <ShieldAlert size={18} />
        {drawingZone ? 'Marcando zona roja...' : 'Marcar zona roja'}
      </button>

      {drawingZone && (
        <button style={styles.finishButton} onClick={finishRedZone}>
          Terminar zona roja
        </button>
      )}

      {route.length > 0 && (
        <button
          style={navigating ? styles.stopButton : styles.navButton}
          onClick={navigating ? stopNavigation : startNavigation}
        >
          {navigating ? <Square size={18} /> : <Play size={18} />}
          {navigating ? 'Detener navegación' : 'Iniciar navegación'}
        </button>
      )}

      <button style={styles.resetButton} onClick={resetAll}>
        <RotateCcw size={18} />
        Reiniciar
      </button>

      {d && (
        <div style={styles.card}>
          <h3 style={styles.cardTitle}>Ruta óptima</h3>

          <div style={styles.timeBox}>
            <Clock size={24} />
            <span style={styles.bigTime}>
              {Math.round(d.duration_minutes)} min
            </span>
            <span style={styles.distance}>{d.distance_km} km</span>
          </div>

          <div style={styles.metric}>
            <Fuel size={18} /> Consumo: {d.fuel_liters} L
          </div>

          <div style={styles.metric}>
            <DollarSign size={18} /> Combustible: ${d.fuel_cost}
          </div>

          <div style={styles.metric}>🛣️ Casetas: ${d.tolls_cost || 0}</div>

          <div style={styles.metric}>
            💰 Costo total viaje: ${d.total_trip_cost || d.fuel_cost}
          </div>

          <div style={styles.metric}>
            <AlertTriangle size={18} /> Zonas evitadas: {redZones.length}
          </div>

          {d.tolls && d.tolls.length > 0 && (
            <div style={styles.tollList}>
              <b>Casetas detectadas:</b>
              {d.tolls.map((toll, index) => (
                <p key={index}>
                  {toll.name} - {toll.road}: ${toll.cost}
                </p>
              ))}
            </div>
          )}

          <p style={styles.note}>
            El tiempo se actualiza recalculando la ruta desde la posición actual.
          </p>
        </div>
      )}

      {!d && (
        <div style={styles.helpBox}>
          <b>Cómo usarlo</b>
          <p>
            Busca origen y destino, o toca el mapa. Luego marca zonas rojas para
            evitarlas.
          </p>
        </div>
      )}
    </aside>

    <main style={styles.mapArea}>
      <MapContainer
        center={[19.4326, -99.1332]}
        zoom={6}
        style={{ height: '100%', width: '100%' }}
      >
        <TileLayer url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />

        <ClickHandler
          onSelect={handleSelect}
          drawingZone={drawingZone}
          onAddZonePoint={addZonePoint}
        />

        {origin && <Marker position={[origin.lat, origin.lng]} />}
        {destination && (
          <Marker position={[destination.lat, destination.lng]} />
        )}
        {currentPosition && (
          <Marker position={[currentPosition.lat, currentPosition.lng]} />
        )}

        {route.length > 0 && (
          <>
            <FitRoute route={route} />
            <Polyline
              positions={route}
              pathOptions={{
                color: '#7c3aed',
                weight: 8,
                opacity: 0.95,
              }}
            />
          </>
        )}

        {currentZone.length > 1 && (
          <Polyline
            positions={currentZone.map((p) => [p.lat, p.lng])}
            pathOptions={{
              color: '#dc2626',
              weight: 4,
              dashArray: '8 8',
            }}
          />
        )}

        {redZones.map((zone) => (
          <Polygon
            key={zone.id}
            positions={zone.points.map((p) => [p.lat, p.lng])}
            pathOptions={{
              color: '#dc2626',
              fillColor: '#f87171',
              fillOpacity: 0.35,
              weight: 3,
            }}
          />
        ))}
      </MapContainer>
    </main>
  </div>
)
}

const styles = {
  page: {
    height: '100vh',
    width: '100vw',
    display: 'flex',
    fontFamily: 'Inter, Arial, sans-serif',
    overflow: 'hidden',
    background: '#faf5ff',
  },
  sidebar: {
    width: 430,
    padding: 22,
    background: 'linear-gradient(180deg, #faf5ff 0%, #f3e8ff 100%)',
    boxShadow: '5px 0 25px rgba(88,28,135,0.25)',
    zIndex: 1000,
    overflowY: 'auto',
  },
  mapArea: {
    flex: 1,
  },
  header: {
    display: 'flex',
    gap: 14,
    alignItems: 'center',
    color: '#581c87',
    marginBottom: 20,
  },
  title: {
    margin: 0,
    fontSize: 24,
  },
  subtitle: {
    margin: 0,
    color: '#7e22ce',
    fontSize: 13,
  },
  vehicleTabs: {
    display: 'grid',
    gridTemplateColumns: 'repeat(4, 1fr)',
    gap: 8,
    marginBottom: 18,
  },
  vehicleButton: {
    border: 'none',
    borderRadius: 16,
    padding: 10,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    gap: 4,
    cursor: 'pointer',
    fontWeight: 'bold',
  },
  searchBox: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    background: 'white',
    borderRadius: 14,
    padding: 8,
    marginBottom: 10,
    boxShadow: '0 4px 12px rgba(126,34,206,0.12)',
  },
  input: {
    flex: 1,
    border: 'none',
    outline: 'none',
    fontSize: 15,
  },
  inputFull: {
    width: '100%',
    height: 42,
    border: '1px solid #d8b4fe',
    borderRadius: 12,
    padding: '0 10px',
    marginBottom: 12,
  },
  label: {
    fontWeight: 'bold',
    fontSize: 13,
    color: '#581c87',
  },
  iconButton: {
    border: 'none',
    background: '#ede9fe',
    color: '#6d28d9',
    borderRadius: 10,
    padding: 8,
    cursor: 'pointer',
  },
  mainButton: {
    width: '100%',
    height: 46,
    border: 'none',
    borderRadius: 14,
    background: '#7c3aed',
    color: 'white',
    fontWeight: 'bold',
    cursor: 'pointer',
    marginBottom: 8,
  },
  dangerButton: {
    width: '100%',
    height: 42,
    border: 'none',
    borderRadius: 14,
    background: '#fce7f3',
    color: '#be123c',
    fontWeight: 'bold',
    cursor: 'pointer',
    marginBottom: 8,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
  },
  dangerActiveButton: {
    width: '100%',
    height: 42,
    border: 'none',
    borderRadius: 14,
    background: '#e11d48',
    color: 'white',
    fontWeight: 'bold',
    cursor: 'pointer',
    marginBottom: 8,
  },
  finishButton: {
    width: '100%',
    height: 40,
    border: 'none',
    borderRadius: 14,
    background: '#be123c',
    color: 'white',
    fontWeight: 'bold',
    cursor: 'pointer',
    marginBottom: 8,
  },
  navButton: {
    width: '100%',
    height: 42,
    border: 'none',
    borderRadius: 14,
    background: '#a855f7',
    color: 'white',
    fontWeight: 'bold',
    cursor: 'pointer',
    marginBottom: 8,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
  },
  stopButton: {
    width: '100%',
    height: 42,
    border: 'none',
    borderRadius: 14,
    background: '#581c87',
    color: 'white',
    fontWeight: 'bold',
    cursor: 'pointer',
    marginBottom: 8,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
  },
  resetButton: {
    width: '100%',
    height: 40,
    border: 'none',
    borderRadius: 14,
    background: '#e9d5ff',
    color: '#581c87',
    fontWeight: 'bold',
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
  },
  card: {
    marginTop: 18,
    background: 'white',
    borderRadius: 18,
    padding: 16,
    boxShadow: '0 8px 20px rgba(126,34,206,0.14)',
  },
  cardTitle: {
    margin: 0,
    color: '#581c87',
  },
  timeBox: {
    marginTop: 12,
    display: 'flex',
    alignItems: 'baseline',
    gap: 10,
    color: '#7c3aed',
  },
  bigTime: {
    fontSize: 30,
    fontWeight: 'bold',
  },
  distance: {
    color: '#6b21a8',
    fontWeight: 'bold',
  },
  metric: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    marginTop: 10,
    color: '#4c1d95',
  },
  note: {
    fontSize: 12,
    color: '#7e22ce',
    marginTop: 12,
  },
  helpBox: {
    marginTop: 18,
    background: 'white',
    borderRadius: 16,
    padding: 14,
    color: '#581c87',
  },
  tollList: {
  marginTop: 10,
  background: '#f3e8ff',
  padding: 10,
  borderRadius: 12,
  color: '#581c87',
  fontSize: 13,
},
}