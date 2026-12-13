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
Añade --help a una búsqueda para ver sus opciones. --json devuelve datos
estructurados. --demo usa cines ficticios en Madrid sin conexión a la red.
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
			return fmt.Errorf("uso: cines mcp [--demo]")
		}
		return a.Server().Run(ctx, &mcp.StdioTransport{})
	case "buscar", "hoy", "cartelera", "estrenos", "pendientes", "cerca", "alertas":
	default:
		return fmt.Errorf("comando desconocido %q. Consulta cines --help", cmd)
	}
	var q planes.Query
	var asJSON, vose bool
	if cmd == "buscar" && len(args) > 0 && !strings.HasPrefix(args[0], "-") {
		q.Film, args = args[0], args[1:]
	}
	fs := flag.NewFlagSet(cmd, flag.ContinueOnError)
	fs.SetOutput(w)
	fs.Usage = func() { fmt.Fprintln(w, "cines "+cmd+" · opciones"); fs.PrintDefaults() }
	fs.StringVar(&q.City, "ciudad", "", "centro de una localidad española")
	fs.StringVar(&q.Coords, "coords", "", "latitud,longitud de referencia")
	fs.Float64Var(&q.Radius, "radio", 0, "radio en km (10 de forma predeterminada)")
	fs.BoolVar(&asJSON, "json", false, "salida JSON")
	fs.BoolVar(&a.Demo, "demo", false, "ejemplo ficticio sin red")
	if cmd != "cerca" {
		fs.StringVar(&q.Cinema, "cine", "", "parte del nombre del cine")
		if cmd != "hoy" {
			fs.StringVar(&q.Date, "fecha", "", "hoy, mañana o YYYY-MM-DD")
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
		if cmd == "pendientes" || cmd == "alertas" {
			fs.BoolVar(&q.Releases, "estrenos", false, "solo estrenos según la cartelera")
		}
	}
	if err := fs.Parse(args); err != nil {
		if errors.Is(err, flag.ErrHelp) {
			return nil
		}
		return err
	}
	if cmd == "buscar" && q.Film == "" && fs.NArg() == 1 {
		q.Film = fs.Arg(0)
	} else if fs.NArg() > 0 {
		return fmt.Errorf("argumentos inesperados. Escribe el título entre comillas")
	}
	if cmd == "buscar" && strings.TrimSpace(q.Film) == "" {
		return fmt.Errorf("uso: cines buscar \"Título\" [opciones]")
	}
	if cmd == "hoy" {
		q.Date = "hoy"
	}
	if cmd == "cerca" {
		data, err := a.near(ctx, q.Place)
		if err != nil {
			return err
		}
		if asJSON {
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
		return fmt.Errorf("usa --limite de 1 a 100")
	}
	if vose {
		q.Format = strings.Trim(q.Format+",VOSE", ",")
	}
	if cmd == "estrenos" {
		q.Releases = true
	}
	q.Watch = cmd == "pendientes" || cmd == "alertas"
	data, err := a.search(ctx, q, cmd == "alertas")
	if err != nil {
		return err
	}
	if asJSON {
		return encode(w, data)
	}
	render(w, data, cmd == "alertas")
	return nil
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
