package app

import (
	"context"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"path/filepath"
	"strconv"
	"strings"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"

	"github.com/mugar123/cines/internal/perfil"
	"github.com/mugar123/cines/internal/planes"
)

const help = `CINES · horarios de cine en España

  cines cinemas Sevilla --radius 4
  cines search Madrid "La odisea" -d tomorrow --after 20:00 --limit 5
  cines search Barcelona --format VOSE,IMAX --arrive-by 23:30 --text
  cines open Madrid "La odisea" --cinema Renoir --time 20:30 --no-browser
  cines watch Madrid "La odisea" --interval 10m
  cines watchlist Madrid -d tomorrow
  cines releases Valencia
  cines alerts Bilbao --releases

En español
  cines cerca --ciudad Sevilla
  cines buscar "La odisea" --ciudad Madrid --desde 20:00 --vose
  cines cartelera --coords 40.4168,-3.7038 --radio 3
  cines estrenos --ciudad Valencia --fecha mañana
  cines pendientes --ciudad Madrid --ocupado 18:00-20:00
  cines alertas --ciudad Bilbao --estrenos
  cines config set ciudad Málaga
  cines letterboxd vincular RUTA
  cines letterboxd estado | desvincular
  cines letterboxd alias "The Odyssey" "La odisea"
  cines calendario conectar RUTA_JSON | estado | desconectar
  cines avisos activar --hora 10:00 [--estrenos]
  cines avisos estado | pausar | borrar-historial
  cines mcp [--demo]

También puedes usar hoy como alias de cartelera para hoy.
Las consultas devuelven JSON. Usa --text o --texto para leerlas en la terminal.
watch emite JSON por línea. open solo abre una sesión inequívoca en una terminal
interactiva o con --browser. Añade --help para ver las opciones del comando.
--demo usa cines ficticios en Madrid sin conexión a la red.
`

func Run(ctx context.Context, args []string, w io.Writer) error {
	if len(args) == 0 {
		fmt.Fprint(w, help)
		return nil
	}
	cmd, args := args[0], args[1:]
	switch cmd {
	case "--help", "-h", "help", "ayuda":
		fmt.Fprint(w, help)
		return nil
	case "--version", "version":
		fmt.Fprintln(w, planes.Version)
		return nil
	}
	store, err := perfil.NewStore()
	if err != nil {
		return err
	}
	a := App{Store: store}
	switch cmd {
	case "calendario":
		return calendar(ctx, w, args)
	case "avisos":
		return a.alertCommand(ctx, w, args)
	case "letterboxd", "config":
		return settings(w, store, cmd, args)
	case "mcp":
		if len(args) == 1 && args[0] == "--demo" {
			a.Demo = true
		} else if len(args) != 0 {
			return usageErrorf("uso: cines mcp [--demo]")
		}
		return a.Server().Run(ctx, &mcp.StdioTransport{})
	case "search", "cinemas", "releases", "watchlist", "alerts", "open", "watch",
		"buscar", "hoy", "cartelera", "estrenos", "pendientes", "cerca", "alertas":
		return a.query(ctx, w, cmd, args)
	default:
		return usageErrorf("comando desconocido %q. Consulta cines --help", cmd)
	}
}

func (a App) query(ctx context.Context, w io.Writer, cmd string, args []string) error {
	var q planes.Query
	var asText, asJSON, vose, browser, noBrowser, once bool
	var at string
	var interval time.Duration
	near := cmd == "cerca" || cmd == "cinemas"
	alert := cmd == "alertas" || cmd == "alerts"
	q.Watch = cmd == "pendientes" || cmd == "watchlist" || alert
	q.Releases = cmd == "estrenos" || cmd == "releases"
	fs := flag.NewFlagSet(cmd, flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	if cmd != "open" && cmd != "watch" {
		fs.BoolVar(&asText, "texto", false, "salida legible en la terminal")
	}
	if cmd == "open" {
		fs.StringVar(&at, "time", "", "hora de inicio exacta HH:MM")
		fs.BoolVar(&browser, "browser", false, "abrir el enlace de una sesión única")
		fs.BoolVar(&noBrowser, "no-browser", false, "devolver el enlace sin abrirlo")
	}
	if cmd == "watch" {
		fs.DurationVar(&interval, "interval", 10*time.Minute, "intervalo entre consultas, mínimo 5m")
		fs.BoolVar(&once, "once", false, "emitir una sola consulta y terminar")
		fs.BoolVar(&q.Watch, "watchlist", false, "cruzar con los pendientes de Letterboxd")
	}
	if cmd == "search" || cmd == "watch" || cmd == "open" {
		fs.StringVar(&q.Film, "movie", "", "título de la película")
	}
	fs.StringVar(&q.City, "ciudad", "", "centro de una localidad española")
	fs.StringVar(&q.Coords, "coords", "", "latitud,longitud de referencia")
	fs.Float64Var(&q.Radius, "radio", 0, "radio en km (10 de forma predeterminada)")
	fs.BoolVar(&asJSON, "json", false, "salida JSON")
	fs.BoolVar(&a.Demo, "demo", false, "ejemplo ficticio sin red")
	if !near {
		fs.StringVar(&q.Cinema, "cine", "", "parte del nombre del cine")
		if cmd != "hoy" {
			fs.StringVar(&q.Date, "fecha", "", "today, tomorrow, hoy, mañana o YYYY-MM-DD")
		}
		fs.StringVar(&q.From, "desde", "", "primer inicio HH:MM")
		fs.StringVar(&q.To, "hasta", "", "último inicio HH:MM")
		fs.StringVar(&q.Deadline, "antes-de", "", "vuelta máxima HH:MM o YYYY-MM-DDTHH:MM")
		fs.BoolVar(&vose, "vose", false, "exigir VOSE")
		fs.StringVar(&q.Format, "formato", "", "VOSE, IMAX, 4DX, Dolby, doblada o 3D. Combina con comas")
		fs.IntVar(&q.Limit, "limite", 10, "sesiones a mostrar, entre 1 y 100")
		fs.IntVar(&q.Out, "ida", 0, "minutos para llegar al cine")
		fs.IntVar(&q.Back, "vuelta", 0, "minutos para volver")
		fs.Func("margen", "minutos de anuncios y tráileres (15 por defecto)", func(s string) error {
			n, err := strconv.Atoi(s)
			q.Extra = &n
			return err
		})
		fs.Func("ocupado", "HH:MM-HH:MM o RFC3339/RFC3339. Se puede repetir", func(s string) error { q.Busy = append(q.Busy, s); return nil })
		fs.BoolVar(&q.Calendar, "agenda", false, "consultar calendario principal mediante Google FreeBusy")
		fs.StringVar(&q.Mode, "modo", "", "pie, coche o transporte con Google Routes y --coords. Puede tener coste")
		if q.Watch || cmd == "watch" {
			fs.BoolVar(&q.Releases, "estrenos", false, "solo estrenos según la cartelera")
		}
	}
	for alias, name := range map[string]string{
		"city": "ciudad", "radius": "radio", "text": "texto", "cinema": "cine",
		"d": "fecha", "date": "fecha", "after": "desde", "before": "hasta",
		"arrive-by": "antes-de", "format": "formato", "limit": "limite",
		"busy": "ocupado", "outbound": "ida", "return": "vuelta", "buffer": "margen",
		"calendar": "agenda", "mode": "modo", "releases": "estrenos",
	} {
		if f := fs.Lookup(name); f != nil {
			fs.Var(f.Value, alias, f.Usage)
		}
	}
	pos, err := parseQueryFlags(fs, args)
	if errors.Is(err, flag.ErrHelp) {
		fmt.Fprintln(w, "cines "+cmd+" · opciones")
		fs.SetOutput(w)
		fs.PrintDefaults()
		return nil
	}
	if err != nil {
		return usageErrorf("%v", err)
	}
	switch cmd {
	case "search", "watch", "open", "cinemas", "releases", "watchlist", "alerts":
		if len(pos) > 0 && q.City == "" && q.Coords == "" {
			q.City, pos = pos[0], pos[1:]
		}
	}
	if (cmd == "buscar" || fs.Lookup("movie") != nil) && len(pos) > 0 && q.Film == "" {
		q.Film, pos = pos[0], pos[1:]
	}
	if len(pos) > 0 {
		return usageErrorf("argumentos inesperados. Escribe el título entre comillas")
	}
	if asText && asJSON {
		return usageErrorf("elige --text o --json")
	}
	if cmd == "buscar" && strings.TrimSpace(q.Film) == "" {
		return usageErrorf("uso: cines buscar \"Título\" [opciones]")
	}
	if cmd == "hoy" {
		q.Date = "hoy"
	}
	if near {
		data, err := a.near(ctx, q.Place)
		if err != nil {
			return err
		}
		if !asText {
			return encode(w, data)
		}
		fmt.Fprintf(w, "%s · %d cines\n", data.Source, len(data.Cinemas))
		for _, c := range data.Cinemas {
			fmt.Fprintf(w, "%5.2f km  %s · %s · %s\n", c.KM, c.Name, c.Address, c.City)
		}
		notices(w, data.Notices)
		return nil
	}
	if q.Limit < 1 || q.Limit > 100 {
		return usageErrorf("usa --limit o --limite de 1 a 100")
	}
	if vose {
		q.Format = strings.Trim(q.Format+",VOSE", ",")
	}
	switch q.Mode {
	case "walk":
		q.Mode = "pie"
	case "drive":
		q.Mode = "coche"
	case "transit":
		q.Mode = "transporte"
	}
	switch cmd {
	case "open":
		if browser && noBrowser {
			return usageErrorf("elige --browser o --no-browser")
		}
		var launch *bool
		if browser || noBrowser {
			launch = &browser
		}
		return a.openTicket(ctx, w, q, at, launch)
	case "watch":
		return a.watch(ctx, w, q, interval, once)
	}
	data, err := a.search(ctx, q, alert)
	if err != nil {
		return err
	}
	if !asText {
		return encode(w, data)
	}
	render(w, data, alert)
	return nil
}

// FlagSet stops at the first positional argument. Resume after each one
// so the city and the title can also appear after options.
func parseQueryFlags(fs *flag.FlagSet, args []string) ([]string, error) {
	var pos []string
	for len(args) > 0 {
		if err := fs.Parse(args); err != nil {
			return nil, err
		}
		n := len(args) - fs.NArg()
		if n > 0 && args[n-1] == "--" {
			return append(pos, fs.Args()...), nil
		}
		if fs.NArg() == 0 {
			break
		}
		pos = append(pos, fs.Arg(0))
		args = fs.Args()[1:]
	}
	return pos, nil
}

func encode(w io.Writer, d any) error {
	enc := json.NewEncoder(w)
	enc.SetIndent("", "  ")
	enc.SetEscapeHTML(false)
	return enc.Encode(d)
}

func notices(w io.Writer, items []string) {
	for _, s := range items {
		fmt.Fprintln(w, "·", s)
	}
}

func hour(stamp, day string) string {
	t, err := time.Parse(time.RFC3339, stamp)
	if err != nil {
		return "sin dato"
	}
	if t.Format(time.DateOnly) != day {
		return t.Format("02/01 15:04")
	}
	return t.Format("15:04")
}

func render(w io.Writer, data planes.Result, alerts bool) {
	caption := "sesiones"
	if alerts {
		caption = "novedades de tu lista"
	}
	fmt.Fprintf(w, "%s · %s · %s · %d de %d %s\n", data.Source, data.Date, data.Zone, len(data.Sessions), data.Found, caption)
	if data.WatchDate != "" {
		fmt.Fprintln(w, "Exportación local de Letterboxd ·", data.WatchDate)
	}
	for _, s := range data.Sessions {
		version := s.Version
		if version == "" {
			version = "versión sin confirmar"
		}
		fmt.Fprintf(w, "\n%s  %s · %s\n      %s · %s · %.2f km\n", hour(s.Start, data.Date), s.Film, version, s.Cinema, s.City, s.KM)
		if s.Out > 0 {
			fmt.Fprintf(w, "      Salir %s (%d min) · ", hour(s.Leave, data.Date), s.Out)
		} else {
			fmt.Fprint(w, "      ")
		}
		fmt.Fprintf(w, "Fin previsto %s", hour(s.End, data.Date))
		if s.Back > 0 {
			fmt.Fprintf(w, " · Vuelta %s (%d min)", hour(s.Return, data.Date), s.Back)
		}
		fmt.Fprintln(w)
		if s.URL != "" {
			fmt.Fprintln(w, "      Entradas", s.URL)
		}
	}
	if len(data.Sessions) > 0 {
		fmt.Fprintf(w, "\nMargen de tráileres y anuncios · %d min\n", data.Extra)
	}
	notices(w, data.Notices)
}

func settings(w io.Writer, s perfil.Store, cmd string, args []string) error {
	cfg, err := s.Config()
	if err != nil {
		return err
	}
	save := func() error { return s.Write("config.json", cfg) }
	if cmd == "config" {
		if len(args) == 0 || len(args) == 1 && args[0] == "ver" {
			return encode(w, cfg.Place)
		}
		if len(args) != 3 || args[0] != "set" {
			return fmt.Errorf("uso: cines config set ciudad|coords|radio VALOR")
		}
		switch args[1] {
		case "ciudad":
			cfg.Place.City = args[2]
			cfg.Place.Coords = ""
		case "coords":
			cfg.Place.Coords = args[2]
			cfg.Place.City = ""
		case "radio":
			cfg.Place.Radius, err = strconv.ParseFloat(args[2], 64)
			if err != nil || cfg.Place.Radius <= 0 {
				return fmt.Errorf("radio no válido")
			}
		default:
			return fmt.Errorf("ajustes disponibles: ciudad, coords y radio")
		}
		check := cfg.Place
		if check.City == "" && check.Coords == "" && args[1] == "radio" {
			check.City = "Madrid"
		}
		if err := check.Validate(); err != nil {
			return err
		}
		if err := save(); err != nil {
			return err
		}
		fmt.Fprintln(w, "Preferencias guardadas localmente.")
		return nil
	}
	usage := fmt.Errorf("uso: cines letterboxd vincular RUTA | estado | alias ORIGINAL LOCAL | desvincular")
	if len(args) == 0 {
		return usage
	}
	switch args[0] {
	case "vincular", "estado":
		if args[0] == "vincular" {
			if len(args) != 2 {
				return usage
			}
			cfg.Export, err = filepath.Abs(args[1])
			if err != nil {
				return err
			}
		} else if len(args) != 1 {
			return usage
		}
		if cfg.Export == "" {
			fmt.Fprintln(w, "Sin exportación vinculada.")
			return nil
		}
		data, err := perfil.Load(cfg.Export, cfg.Aliases)
		if errors.Is(err, perfil.ErrNoExport) {
			if args[0] == "vincular" {
				if err := save(); err != nil {
					return err
				}
			}
			fmt.Fprintln(w, "Carpeta vinculada. Guarda allí un archivo letterboxd-*.zip o watchlist.csv.")
			return nil
		}
		if err != nil {
			return err
		}
		if args[0] == "vincular" {
			if err = save(); err != nil {
				return err
			}
		}
		fmt.Fprintf(w, "Letterboxd · exportación local · %d pendientes · archivo del %s\n", len(data.Films), data.Updated.Format(time.RFC3339))
	case "desvincular":
		if len(args) != 1 {
			return usage
		}
		cfg.Export = ""
		cfg.Aliases = nil
		if err = save(); err != nil {
			return err
		}
		fmt.Fprintln(w, "Referencia y equivalencias eliminadas. Los archivos originales se conservan.")
	case "alias":
		if len(args) != 3 || planes.Key(args[1]) == "" || planes.Key(args[2]) == "" {
			return usage
		}
		if cfg.Aliases == nil {
			cfg.Aliases = map[string]string{}
		}
		if err := perfil.ValidateAlias(args[2]); err != nil {
			return err
		}
		cfg.Aliases[perfil.AliasKey(args[1])] = args[2]
		if err = save(); err != nil {
			return err
		}
		fmt.Fprintln(w, "Equivalencia local guardada.")
	default:
		return usage
	}
	return nil
}
