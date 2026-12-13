package app

import (
	"cmp"
	"context"
	"fmt"
	"math"
	"slices"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"

	"github.com/mugar123/cines/internal/planes"
)

type planInput struct {
	planes.Query
	// An explicit zero-minute journey is different from an omitted one.
	Out       *int   `json:"ida,omitempty" jsonschema:"Minutos de ida previstos por el usuario. Omitir si se desconocen."`
	Back      *int   `json:"vuelta,omitempty" jsonschema:"Minutos de regreso previstos por el usuario. Omitir si se desconocen."`
	Limit     *int   `json:"limite,omitempty" jsonschema:"De 1 a 100 opciones. Por defecto 3 para planificar y 10 para comparar."`
	Criterion string `json:"criterio,omitempty" jsonschema:"cercania (predeterminado), inicio, regreso o trayecto (suma de ida y vuelta)."`
	Preferred string `json:"formato_preferido,omitempty" jsonschema:"Prioriza las sesiones con todas estas etiquetas separadas por coma. Usa formato para exigirlas."`
	MaxOut    *int   `json:"max_ida_min,omitempty" jsonschema:"Máximo de ida en minutos. Requiere ida o modo."`
	MaxBack   *int   `json:"max_vuelta_min,omitempty" jsonschema:"Máximo de vuelta en minutos. Requiere vuelta o modo."`
	Cinemas   []int  `json:"cines,omitempty" jsonschema:"IDs de cines admitidos para la misma fecha."`
	Films     []int  `json:"peliculas,omitempty" jsonschema:"IDs de películas admitidas para la misma fecha."`
}

type planResult struct {
	planes.Result
	Criterion      string       `json:"criterio"`
	Order          string       `json:"orden"`
	Recommendation string       `json:"recomendacion,omitempty"`
	Sessions       []planOption `json:"sesiones"`
}

type planOption struct {
	planes.Session
	Out       *int       `json:"ida_min,omitempty"`
	Back      *int       `json:"vuelta_min,omitempty"`
	Leave     string     `json:"salir,omitempty"`
	Travel    *int       `json:"trayecto_min,omitempty"`
	Preferred *bool      `json:"cumple_preferencia,omitempty"`
	Delta     *planDelta `json:"diferencia_con_primera,omitempty"`
}

type planDelta struct {
	KM     float64 `json:"km"`
	Start  int     `json:"inicio_min"`
	End    *int    `json:"fin_min,omitempty"`
	Return *int    `json:"regreso_min,omitempty"`
	Travel *int    `json:"trayecto_min,omitempty"`
}

func (a App) registerPlans(srv *mcp.Server) {
	for name, description := range map[string]string{
		"plan_movie":       "Recomienda una sesión de cine y explica la elección. Incluye hasta tres opciones por defecto.",
		"compare_sessions": "Compara sesiones de una fecha. Las diferencias son respecto a la primera opción. Minutos positivos indican una hora posterior o un trayecto más largo.",
	} {
		mcp.AddTool(srv, &mcp.Tool{
			Name:        name,
			Description: description + " Usa modo y agenda solo a petición del usuario. Para regreso indica vuelta y para trayecto indica ida y vuelta, salvo que uses modo. No compra entradas.",
			Annotations: &mcp.ToolAnnotations{ReadOnlyHint: true},
		}, func(ctx context.Context, _ *mcp.CallToolRequest, in planInput) (*mcp.CallToolResult, planResult, error) {
			data, err := a.plan(ctx, in, name == "compare_sessions")
			return nil, data, err
		})
	}
}

func (a App) plan(ctx context.Context, in planInput, compare bool) (planResult, error) {
	var zero planResult
	tags, err := planes.CheckFormat(in.Preferred)
	if err != nil {
		return zero, err
	}
	in.Criterion = planes.Key(in.Criterion)
	switch in.Criterion {
	case "":
		in.Criterion = "cercania"
	case "cercania", "inicio", "regreso", "trayecto":
	default:
		return zero, fmt.Errorf("criterio no válido. Usa cercania, inicio, regreso o trayecto")
	}
	for _, ids := range [][]int{in.Cinemas, in.Films} {
		if len(ids) > 100 || len(ids) > 0 && slices.Min(ids) <= 0 {
			return zero, fmt.Errorf("usa hasta 100 IDs positivos en cines y peliculas")
		}
	}
	for _, v := range []*int{in.MaxOut, in.MaxBack} {
		if v != nil && (*v < 0 || *v > 600) {
			return zero, fmt.Errorf("usa máximos de ida y vuelta de 0 a 600 minutos")
		}
	}
	if in.Mode != "" && (in.Out != nil || in.Back != nil) {
		return zero, fmt.Errorf("modo es incompatible con ida o vuelta manuales")
	}
	if in.Mode == "" {
		if in.Out == nil && (in.MaxOut != nil || in.Criterion == "trayecto") {
			return zero, fmt.Errorf("indica ida o solicita una ruta con modo")
		}
		if in.Back == nil && (in.MaxBack != nil || in.Criterion == "trayecto" || in.Criterion == "regreso") {
			return zero, fmt.Errorf("indica vuelta o solicita una ruta con modo")
		}
	}
	q := in.Query
	q.FilmIDs, q.CinemaIDs = in.Films, in.Cinemas
	if in.Out != nil {
		q.Out = *in.Out
	}
	if in.Back != nil {
		q.Back = *in.Back
	}
	q.Limit = 3
	if compare {
		q.Limit = 10
	}
	if in.Limit != nil {
		if *in.Limit < 1 || *in.Limit > 100 {
			return zero, fmt.Errorf("límite de 1 a 100")
		}
		q.Limit = *in.Limit
	}
	raw, err := a.searchAll(ctx, q)
	if err != nil {
		return zero, err
	}
	return in.rank(raw, tags, q.Limit, compare), nil
}

func (in planInput) rank(raw planes.Result, tags []string, limit int, compare bool) planResult {
	result := planResult{Result: raw, Criterion: in.Criterion, Sessions: []planOption{}}
	result.Result.Sessions = nil
	knownOut, knownBack := in.Mode != "" || in.Out != nil, in.Mode != "" || in.Back != nil
	if !knownBack && (in.Deadline != "" || knownOut) {
		result.Notices = append(result.Notices, "Sin tiempo de vuelta, solo se comprueba el horario hasta el fin estimado.")
	}
	if !knownOut && knownBack {
		result.Notices = append(result.Notices, "Sin tiempo de ida, solo se comprueba el horario desde el inicio.")
	}
	for _, s := range raw.Sessions {
		if (in.MaxOut != nil && s.Out > *in.MaxOut) || (in.MaxBack != nil && s.Back > *in.MaxBack) {
			continue
		}
		opt := planOption{Session: s}
		if knownOut {
			opt.Out, opt.Leave = new(s.Out), s.Leave
		}
		if knownBack {
			opt.Back = new(s.Back)
		} else {
			opt.Return = ""
		}
		if knownOut && knownBack {
			opt.Travel = new(s.Out + s.Back)
		}
		if len(tags) > 0 {
			opt.Preferred = new(planes.HasTags(s.Version, tags))
		}
		result.Sessions = append(result.Sessions, opt)
	}

	// Search already orders ties by start, distance and cinema ID.
	result.Order = map[string]string{
		"cercania": "Menor distancia al cine.",
		"inicio":   "Inicio más temprano.",
		"regreso":  "Regreso estimado más temprano. Las horas desconocidas van al final de cada grupo.",
		"trayecto": "Menor suma de ida y vuelta.",
	}[in.Criterion]
	if len(tags) > 0 {
		result.Order = "Primero las sesiones con " + in.Preferred + ". " + result.Order
	}
	result.Order += " En caso de empate, primero el inicio más temprano y después la menor distancia."
	slices.SortStableFunc(result.Sessions, func(a, b planOption) int {
		if a.Preferred != nil && *a.Preferred != *b.Preferred {
			if *a.Preferred {
				return -1
			}
			return 1
		}
		switch in.Criterion {
		case "cercania":
			return cmp.Compare(a.KM, b.KM)
		case "regreso":
			if a.Return == "" || b.Return == "" {
				return cmp.Compare(b.Return, a.Return)
			}
			return planTime(a.Return).Compare(planTime(b.Return))
		case "trayecto":
			return cmp.Compare(*a.Travel, *b.Travel)
		}
		return 0
	})
	result.Found = len(result.Sessions)
	if result.Found == 0 {
		return result
	}
	result.Sessions = result.Sessions[:min(limit, result.Found)]
	first := result.Sessions[0]
	if compare {
		for i := range result.Sessions {
			result.Sessions[i].Delta = result.Sessions[i].difference(first)
		}
	} else {
		result.Recommendation = first.explain(in.Criterion)
	}
	return result
}

// The planner emits RFC3339 timestamps. Compare instants even across a
// midnight or a seasonal change of UTC offset.
func planTime(stamp string) time.Time {
	t, _ := time.Parse(time.RFC3339, stamp)
	return t
}

func (s planOption) difference(first planOption) *planDelta {
	minutes := func(a, b string) *int {
		if a == "" || b == "" {
			return nil
		}
		return new(int(planTime(a).Sub(planTime(b)) / time.Minute))
	}
	d := &planDelta{
		KM:     math.Round((s.KM-first.KM)*1000) / 1000,
		Start:  int(planTime(s.Start).Sub(planTime(first.Start)) / time.Minute),
		End:    minutes(s.End, first.End),
		Return: minutes(s.Return, first.Return),
	}
	if s.Travel != nil && first.Travel != nil {
		d.Travel = new(*s.Travel - *first.Travel)
	}
	return d
}

func (s planOption) explain(criterion string) string {
	prefix := fmt.Sprintf("%s en %s a las %s. ", s.Film, s.Cinema, planTime(s.Start).Format("15:04"))
	group := "las sesiones compatibles"
	if s.Preferred != nil {
		if *s.Preferred {
			group = "las sesiones con el formato preferido"
		} else {
			prefix += "Ninguna sesión compatible cumple el formato preferido. "
		}
	}
	switch criterion {
	case "inicio":
		return prefix + "Es la primera de " + group + "."
	case "regreso":
		if s.Return == "" {
			return prefix + "Falta la duración para estimar la vuelta."
		}
		return prefix + "Entre " + group + ", es la que permite volver antes, hacia las " + planTime(s.Return).Format("15:04 del 02/01") + "."
	case "trayecto":
		return prefix + fmt.Sprintf("Entre %s, tiene el trayecto más corto, %d minutos de ida y vuelta.", group, *s.Travel)
	default:
		return prefix + fmt.Sprintf("Entre %s, es la del cine más cercano, a %g km.", group, s.KM)
	}
}
