// Package planes combines Spanish cinema listings and a traveller's constraints.
package planes

import (
	"context"
	"fmt"
	"math"
	"strconv"
	"strings"
	"time"
	_ "time/tzdata"
	"unicode"

	"golang.org/x/text/unicode/norm"
)

const Version = "0.4.0"
const SourceName = "CarteleraCines.es"

type Place struct {
	City   string  `json:"ciudad,omitempty" jsonschema:"Localidad española. Se toma su centro si no hay coordenadas."`
	Coords string  `json:"coords,omitempty" jsonschema:"Latitud,longitud con punto decimal. Alternativa a ciudad. Solo con permiso del usuario."`
	Radius float64 `json:"radio,omitempty" jsonschema:"Radio en km. Predeterminado 10. Máximo 200."`
}

type Query struct {
	Place
	// Internal selection for ranking and ticket lookup, before calling Routes.
	CinemaIDs []int    `json:"-"`
	FilmIDs   []int    `json:"-"`
	Film      string   `json:"pelicula,omitempty" jsonschema:"Título de la película. Si se omite se consulta la cartelera."`
	Cinema    string   `json:"cine,omitempty" jsonschema:"Fragmento del nombre del cine."`
	Date      string   `json:"fecha,omitempty" jsonschema:"YYYY-MM-DD en el cine, hoy o mañana."`
	From      string   `json:"desde,omitempty" jsonschema:"Primera hora de inicio (HH:MM)."`
	To        string   `json:"hasta,omitempty" jsonschema:"Última hora de inicio (HH:MM)."`
	Deadline  string   `json:"antes_de,omitempty" jsonschema:"Hora máxima de vuelta (HH:MM o YYYY-MM-DDTHH:MM)."`
	Format    string   `json:"formato,omitempty" jsonschema:"Exigir todas las etiquetas separadas por coma. VOSE, IMAX, 4DX, Dolby, doblada o 3D."`
	Busy      []string `json:"ocupado,omitempty" jsonschema:"Intervalos ocupados HH:MM-HH:MM locales o RFC3339/RFC3339. Nunca títulos ni asistentes."`
	Out       int      `json:"ida,omitempty" jsonschema:"Minutos de ida previstos por el usuario."`
	Back      int      `json:"vuelta,omitempty" jsonschema:"Minutos de regreso previstos por el usuario."`
	Extra     *int     `json:"margen,omitempty" jsonschema:"Minutos de publicidad y tráileres. Por defecto 15."`
	Mode      string   `json:"modo,omitempty" jsonschema:"Opcional. pie, coche o transporte. Consulta Google Routes con coste potencial, solo si se ha solicitado y hay coordenadas."`
	Calendar  bool     `json:"agenda,omitempty" jsonschema:"Consultar la disponibilidad en Google Calendar si el usuario lo pide y autorizó el acceso."`
	Releases  bool     `json:"estrenos,omitempty" jsonschema:"Limitar a estrenos de la cartelera local."`
	Watch     bool     `json:"pendientes,omitempty" jsonschema:"Cruzar localmente con la última exportación de Letterboxd vinculada."`
	Limit     int      `json:"limite,omitempty" jsonschema:"Resultados a devolver, de 1 a 100. Por defecto 10."`
}

type Cinema struct {
	ID       int     `json:"id"`
	Name     string  `json:"nombre"`
	Address  string  `json:"direccion"`
	City     string  `json:"localidad_nombre"`
	Postcode string  `json:"codigo_postal,omitempty"`
	KM       float64 `json:"distancia_km"`
}

type Listing struct {
	FilmID, CinemaID, Year, Minutes                    int
	Title, Original, Date, Hour, Version, URL, Release string
}

type Source interface {
	Nearby(context.Context, Place) ([]Cinema, error)
	Listings(ctx context.Context, city, day, film string, releases bool) ([]Listing, error)
}

type Film struct {
	Name string
	Year int

	// A local translation preserves the title and year from the CSV.
	ExportName string
	ExportYear int
	// A manually confirmed CarteleraCines ID supersedes title matching.
	CarteleraID int
}

type Watchlist struct {
	Films   []Film
	Updated time.Time
}

type Interval struct{ Start, End time.Time }

type Trip struct{ Out, Back int }

type Services interface {
	FreeBusy(context.Context, time.Time, time.Time) ([]Interval, error)
	Travel(context.Context, Place, Cinema, string, time.Time, time.Time) (Trip, error)
}

type Session struct {
	CinemaID int     `json:"cine_id"`
	ID       int     `json:"pelicula_id"`
	Film     string  `json:"pelicula"`
	Cinema   string  `json:"cine"`
	City     string  `json:"ciudad"`
	KM       float64 `json:"km"`
	Version  string  `json:"version"`
	Minutes  int     `json:"duracion_min,omitempty"`
	Out      int     `json:"ida_min"`
	Back     int     `json:"vuelta_min"`
	Leave    string  `json:"salir"`
	Start    string  `json:"inicio"`
	End      string  `json:"fin_estimado,omitempty"`
	Return   string  `json:"regreso_estimado,omitempty"`
	URL      string  `json:"entrada,omitempty"`
}

type Result struct {
	Source    string    `json:"fuente"`
	Zone      string    `json:"zona"`
	Date      string    `json:"fecha"`
	Extra     int       `json:"margen_min"`
	Found     int       `json:"total_encontrado"`
	WatchDate string    `json:"fecha_exportacion_local,omitempty"`
	Sessions  []Session `json:"sesiones"`
	Notices   []string  `json:"avisos,omitempty"`
}

type Nearby struct {
	Source  string   `json:"fuente"`
	Cinemas []Cinema `json:"cines"`
	Notices []string `json:"avisos,omitempty"`
}

// Key keeps word boundaries to avoid matching 3D inside an unrelated label.
func Key(s string) string {
	var b strings.Builder
	for _, r := range norm.NFD.String(strings.ToLower(s)) {
		switch {
		case unicode.Is(unicode.Mn, r):
			continue
		case unicode.IsLetter(r) || unicode.IsDigit(r):
			b.WriteRune(r)
		default:
			b.WriteByte(' ')
		}
	}
	return strings.Join(strings.Fields(b.String()), " ")
}

func Coords(s string) (float64, float64, error) {
	a, b, ok := strings.Cut(s, ",")
	lat, e := strconv.ParseFloat(strings.TrimSpace(a), 64)
	lon, f := strconv.ParseFloat(strings.TrimSpace(b), 64)
	if !ok || e != nil || f != nil || math.IsNaN(lat) || math.IsNaN(lon) || math.Abs(lat) > 90 || math.Abs(lon) > 180 {
		return 0, 0, fmt.Errorf("usa --coords latitud,longitud, por ejemplo 40.4168,-3.7038")
	}
	return lat, lon, nil
}

func (p *Place) Validate() error {
	p.City = strings.TrimSpace(p.City)
	if (p.City == "") == (p.Coords == "") {
		return fmt.Errorf("indica una sola ubicación con --ciudad o --coords")
	}
	if p.Coords != "" {
		if _, _, err := Coords(p.Coords); err != nil {
			return err
		}
	}
	if p.Radius == 0 {
		p.Radius = 10
	}
	if p.Radius < 0 || p.Radius > 200 || math.IsNaN(p.Radius) {
		return fmt.Errorf("el radio debe estar entre 0 y 200 km, sin incluir 0")
	}
	return nil
}

func (p Place) Zone(cinemas []Cinema) *time.Location {
	zone := "Europe/Madrid"
	lat, _, _ := Coords(p.Coords)
	if p.Coords != "" && lat < 31 {
		zone = "Atlantic/Canary"
	}
	for _, c := range cinemas {
		if len(c.Postcode) != 5 {
			continue
		}
		if strings.HasPrefix(c.Postcode, "35") || strings.HasPrefix(c.Postcode, "38") {
			zone = "Atlantic/Canary"
		}
		break
	}
	loc, _ := time.LoadLocation(zone)
	return loc
}

func CheckFormat(input string) ([]string, error) {
	if input == "" {
		return nil, nil
	}
	tags := strings.Split(input, ",")
	for i, v := range tags {
		tag := Key(v)
		switch tag {
		case "vose", "imax", "4dx", "dolby", "doblada", "3d":
			tags[i] = tag
		default:
			return nil, fmt.Errorf("formato no reconocido %q. Usa VOSE, IMAX, 4DX, Dolby, doblada o 3D", v)
		}
	}
	return tags, nil
}

// HasTags matches every normalized format returned by CheckFormat.
func HasTags(version string, tags []string) bool {
	label := " " + Key(version) + " "
	for _, tag := range tags {
		if strings.Contains(label, " "+tag+" ") {
			continue
		}
		if tag == "vose" && strings.Contains(label, " v o s e ") {
			continue
		}
		if tag == "doblada" && (strings.Contains(label, " doblado ") || strings.Contains(label, " doblada al castellano ")) {
			continue
		}
		return false
	}
	return true
}
