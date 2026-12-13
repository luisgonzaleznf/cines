package app

import (
	"cmp"
	"context"
	"fmt"
	"slices"
	"strings"
	"time"

	"github.com/mugar123/cines/internal/planes"
)

type releaseInput struct {
	planes.Place
	Date     string `json:"fecha,omitempty" jsonschema:"Inicio local del intervalo de sesiones. Por defecto hoy."`
	Days     *int   `json:"dias,omitempty" jsonschema:"Número de días consecutivos entre 1 y 14. Por defecto 7."`
	Upcoming bool   `json:"solo_proximos,omitempty" jsonschema:"Solo películas cuya fecha de estreno confirmada sea posterior a hoy."`
	Limit    *int   `json:"limite,omitempty" jsonschema:"Entre 1 y 100 películas. Por defecto 20."`
}
type releaseResult struct {
	Source  string        `json:"fuente"`
	Zone    string        `json:"zona"`
	From    string        `json:"desde"`
	To      string        `json:"hasta"`
	Films   []releaseFilm `json:"peliculas"`
	Found   int           `json:"total_encontrado"`
	Notices []string      `json:"avisos,omitempty"`
}
type releaseFilm struct {
	ID      int    `json:"pelicula_id"`
	Title   string `json:"titulo"`
	Release string `json:"fecha_estreno,omitempty"`
	Status  string `json:"estado"`
	First   string `json:"primera_sesion"`
	Count   int    `json:"sesiones"`
	Cinemas []int  `json:"cines"`
}

func (a App) releases(ctx context.Context, in releaseInput) (releaseResult, error) {
	var zero releaseResult
	days, limit := 7, 20
	if in.Days != nil {
		days = *in.Days
	}
	if in.Limit != nil {
		limit = *in.Limit
	}
	if days < 1 || days > 14 || limit < 1 || limit > 100 {
		return zero, fmt.Errorf("usa de 1 a 14 días y un límite de 1 a 100 películas")
	}
	ctx, cancel := context.WithTimeout(ctx, 60*time.Second)
	defer cancel()
	area, close, err := a.area(ctx, in.Place, in.Date)
	if err != nil {
		return zero, err
	}
	defer close()
	return area.releaseWindow(ctx, days, limit, in.Upcoming)
}

func (area catalogArea) releaseWindow(ctx context.Context, days, limit int, upcoming bool) (releaseResult, error) {
	zone := area.Now.Location()
	today := area.Now.Format(time.DateOnly)
	first, err := time.ParseInLocation(time.DateOnly, area.Day, zone)
	if err != nil {
		return releaseResult{}, err
	}
	out := releaseResult{Source: area.Source, Zone: zone.String(), From: area.Day, To: first.AddDate(0, 0, days-1).Format(time.DateOnly), Films: []releaseFilm{}, Notices: area.Notices}
	if area.Day < today {
		return out, fmt.Errorf("elige hoy o una fecha posterior para consultar estrenos")
	}
	ids := make(map[int]bool)
	var cities []string
	for _, c := range area.Cinemas {
		ids[c.ID] = true
		if !slices.Contains(cities, c.City) {
			cities = append(cities, c.City)
		}
	}
	if len(cities) > planes.MaxCities {
		cities = cities[:planes.MaxCities]
		out.Notices = append(out.Notices, "Cobertura parcial. Solo se han consultado las seis localidades más cercanas.")
	}
	var firstErr error
	failed := 0
	films := map[int]*releaseFilm{}
	type slotKey struct {
		film, cinema int
		start        time.Time
		version      string
	}
	seen := map[slotKey]bool{}
	for _, city := range cities {
		rows, err := area.Releases(ctx, city, out.From, out.To)
		if err != nil {
			if ctx.Err() != nil {
				return out, ctx.Err()
			}
			if firstErr == nil {
				firstErr = err
			}
			failed++
			out.Notices = append(out.Notices, "No se pudo consultar "+city+".")
			continue
		}
		for _, row := range rows {
			if !ids[row.CinemaID] || row.FilmID <= 0 || strings.TrimSpace(row.Title) == "" || row.Date < out.From || row.Date > out.To {
				continue
			}
			start, err := planes.ParseLocal(row.Date, row.Hour, zone)
			if err != nil || start.Before(area.Now) {
				continue
			}
			key := slotKey{row.FilmID, row.CinemaID, start, row.Version}
			if seen[key] {
				continue
			}
			seen[key] = true
			f := films[row.FilmID]
			if f == nil {
				f = &releaseFilm{ID: row.FilmID, Title: row.Title, Status: "sin_fecha", First: start.Format(time.RFC3339)}
				films[row.FilmID] = f
			}
			if _, err := time.Parse(time.DateOnly, row.Release); err == nil {
				f.Release = row.Release
				f.Status = "en_cartelera"
				if f.Release > today {
					f.Status = "proximo"
				}
			}
			if start.Before(planTime(f.First)) {
				f.First = start.Format(time.RFC3339)
			}
			f.Count++
			if !slices.Contains(f.Cinemas, row.CinemaID) {
				f.Cinemas = append(f.Cinemas, row.CinemaID)
			}
		}
	}
	if firstErr != nil && failed == len(cities) {
		return out, firstErr
	}
	for _, f := range films {
		if upcoming && f.Status != "proximo" {
			continue
		}
		slices.Sort(f.Cinemas)
		out.Films = append(out.Films, *f)
	}
	slices.SortFunc(out.Films, func(a, b releaseFilm) int {
		return cmp.Or(planTime(a.First).Compare(planTime(b.First)), cmp.Compare(a.Title, b.Title), cmp.Compare(a.ID, b.ID))
	})
	out.Found = len(out.Films)
	out.Films = out.Films[:min(limit, len(out.Films))]
	out.Notices = append(out.Notices, "Solo estrenos etiquetados con pases publicados en la zona. Un preestreno puede preceder a la fecha oficial.")
	return out, nil
}
