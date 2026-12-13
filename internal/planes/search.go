package planes

import (
	"cmp"
	"context"
	"errors"
	"fmt"
	"math"
	"slices"
	"strings"
	"time"
)

// Bound the fan-out even when the search radius covers an entire province.
const MaxCities = 6
const maxRoutedSessions = 5

var ErrNoRoute = errors.New("no hay una ruta compatible con el horario")

type Planner struct {
	Source   Source
	Services Services
	Now      time.Time
	Demo     bool
	All      bool // Keep all candidates until first-appearance alerts are deduplicated.
}

func (p Planner) Nearby(ctx context.Context, place Place) (Nearby, error) {
	result := Nearby{Source: SourceName, Cinemas: []Cinema{}}
	if err := place.Validate(); err != nil {
		return result, err
	}
	if p.Demo {
		result.Source = "Demostración ficticia en Madrid"
	}
	all, err := p.Source.Nearby(ctx, place)
	if err != nil {
		return result, err
	}
	if len(all) >= 50 {
		result.Notices = append(result.Notices, "El proveedor devuelve como máximo 50 cines cercanos.")
	}
	seen := map[int]bool{}
	for _, cinema := range all {
		if cinema.KM > place.Radius || seen[cinema.ID] {
			continue
		}
		seen[cinema.ID] = true
		cinema.KM = math.Round(cinema.KM*1000) / 1000
		result.Cinemas = append(result.Cinemas, cinema)
	}
	slices.SortStableFunc(result.Cinemas, func(a, b Cinema) int { return cmp.Compare(a.KM, b.KM) })
	if place.City != "" {
		result.Notices = append(result.Notices, "Distancias desde la referencia de la localidad, no desde tu posición.")
	}
	return result, nil
}

type candidate struct {
	listing    Listing
	cinema     Cinema
	start, end time.Time
}

func (p Planner) Search(ctx context.Context, q Query, watch Watchlist) (Result, error) {
	res := Result{Sessions: []Session{}}
	if err := q.Place.Validate(); err != nil {
		return res, err
	}
	if q.Limit == 0 {
		q.Limit = 10
	}
	if p.Demo && (q.Mode != "" || q.Calendar) {
		return res, fmt.Errorf("la demostración funciona sin servicios externos. Usa --ida, --vuelta y --ocupado")
	}
	nearby, err := p.Nearby(ctx, q.Place)
	if err != nil {
		return res, err
	}
	res.Source = nearby.Source
	res.Notices = nearby.Notices
	zone := q.Place.Zone(nearby.Cinemas)
	res.Zone = zone.String()
	now := p.Now.In(zone)
	rules, err := q.constraints(now)
	if err != nil {
		return res, err
	}
	res.Date = rules.day
	res.Extra = rules.extra
	if q.Watch {
		res.WatchDate = stamp(watch.Updated)
		res.Notices = append(res.Notices, "Solo coincidencias inequívocas por título y año o ID confirmado. Para traducciones usa letterboxd alias.")
	}
	if q.Mode == "" && q.Out == 0 && q.Back == 0 {
		res.Notices = append(res.Notices, "Sin desplazamiento. Indica ida y vuelta para incluirlos.")
	}
	if q.Mode != "" {
		res.Notices = append(res.Notices, "Trayectos estimados por Google Maps. No se incluye el aparcamiento.")
	}
	if q.Mode == "pie" {
		res.Notices = append(res.Notices, "Las rutas a pie están en beta y pueden omitir aceras o caminos peatonales.")
	}
	if q.Mode == "coche" {
		res.Notices = append(res.Notices, "El cálculo en coche no tiene en cuenta el tráfico en tiempo real.")
	}
	if len(rules.tags) > 0 {
		res.Notices = append(res.Notices, "Solo se incluyen etiquetas confirmadas por la cartelera.")
	}
	cinemas := map[int]Cinema{}
	var cities []string
	for _, c := range nearby.Cinemas {
		if len(q.CinemaIDs) > 0 && !slices.Contains(q.CinemaIDs, c.ID) {
			continue
		}
		if q.Cinema != "" && !strings.Contains(Key(c.Name), Key(q.Cinema)) {
			continue
		}
		cinemas[c.ID] = c
		if !slices.Contains(cities, c.City) {
			cities = append(cities, c.City)
		}
	}
	if len(cities) > MaxCities {
		cities = cities[:MaxCities]
		res.Notices = append(res.Notices, fmt.Sprintf("Cobertura parcial. Solo se han consultado las %d localidades más cercanas.", MaxCities))
	}
	if len(cities) == 0 {
		return res, nil
	}
	var allListings []Listing
	var options []candidate
	var firstErr error
	failed, invalid, unknown := 0, 0, 0
	seen := map[string]bool{}
	for _, city := range cities {
		shows, err := p.Source.Listings(ctx, city, rules.day, q.Film, q.Releases)
		if err != nil {
			if ctx.Err() != nil {
				return res, ctx.Err()
			}
			if firstErr == nil {
				firstErr = err
			}
			failed++
			res.Notices = append(res.Notices, "Cobertura parcial. No se pudo consultar "+city+".")
			continue
		}
		allListings = append(allListings, shows...)
	}
	if failed == len(cities) {
		return res, firstErr
	}
	// Identify ambiguous titles across all municipalities before filtering
	// on time, language or cinema. A filter must not resolve a homonym.
	var match func(Listing) bool
	if q.Watch {
		match = watch.MatchListings(allListings)
	}
	for _, show := range allListings {
		if len(q.FilmIDs) > 0 && !slices.Contains(q.FilmIDs, show.FilmID) {
			continue
		}
		cinema, ok := cinemas[show.CinemaID]
		if !ok || show.Date != rules.day || !HasTags(show.Version, rules.tags) || (q.Watch && !match(show)) {
			continue
		}
		t, err := ParseLocal(show.Date, show.Hour, zone)
		if err != nil || show.Title == "" {
			invalid++
			continue
		}
		if t.Before(now) || t.Before(rules.from) || (!rules.to.IsZero() && t.After(rules.to)) {
			continue
		}
		key := fmt.Sprintf("%d|%d|%s|%s|%s", show.CinemaID, show.FilmID, show.Title, t, show.Version)
		if seen[key] {
			continue
		}
		seen[key] = true
		var end time.Time
		if show.Minutes > 0 {
			end = shift(t, show.Minutes+rules.extra)
			if !rules.fits(now, t, end) {
				continue
			}
		} else if len(rules.busy) > 0 || q.Calendar || q.Deadline != "" || q.Mode != "" {
			unknown++
			continue
		}
		options = append(options, candidate{show, cinema, t, end})
	}
	if invalid > 0 {
		res.Notices = append(res.Notices, fmt.Sprintf("%d sesiones omitidas por datos incompletos u hora ambigua.", invalid))
	}
	if unknown > 0 {
		res.Notices = append(res.Notices, fmt.Sprintf("%d sesiones omitidas al no conocer la duración.", unknown))
	}
	slices.SortFunc(options, func(a, b candidate) int {
		return cmp.Or(a.start.Compare(b.start), cmp.Compare(a.cinema.KM, b.cinema.KM), cmp.Compare(a.cinema.ID, b.cinema.ID), cmp.Compare(a.listing.Title, b.listing.Title), cmp.Compare(a.listing.Version, b.listing.Version))
	})
	if (q.Mode != "" || q.Calendar) && p.Services == nil {
		return res, fmt.Errorf("servicios de agenda o rutas sin configurar")
	}
	if q.Calendar && len(options) > 0 {
		// Cover both journeys, including returns after midnight.
		from := options[0].start
		to := options[0].end
		for _, o := range options {
			if o.end.After(to) {
				to = o.end
			}
		}
		busy, err := p.Services.FreeBusy(ctx, shift(from, -600), shift(to, 600))
		if err != nil {
			return res, err
		}
		rules.busy = append(rules.busy, busy...)
	}
	routed, noRoute := 0, 0
	for _, o := range options {
		trip := Trip{Out: q.Out, Back: q.Back}
		if q.Mode != "" {
			if !rules.fits(now, o.start, o.end) {
				continue
			}
			if routed >= maxRoutedSessions {
				res.Notices = append(res.Notices, "Cobertura parcial. Rutas limitadas a las cinco primeras sesiones para controlar el coste.")
				break
			}
			routed++
			trip, err = p.Services.Travel(ctx, q.Place, o.cinema, q.Mode, o.start, o.end)
			if errors.Is(err, ErrNoRoute) {
				noRoute++
				continue
			}
			if err != nil {
				return res, err
			}
		}
		leave := shift(o.start, -trip.Out)
		var back time.Time
		if !o.end.IsZero() {
			back = shift(o.end, trip.Back)
		}
		if !rules.fits(now, leave, back) {
			continue
		}
		s := o.listing
		res.Sessions = append(res.Sessions, Session{ID: s.FilmID, CinemaID: s.CinemaID, Film: s.Title, Cinema: o.cinema.Name, City: o.cinema.City, KM: o.cinema.KM, Version: s.Version, Minutes: s.Minutes, Out: trip.Out, Back: trip.Back, Leave: stamp(leave), Start: stamp(o.start), End: stamp(o.end), Return: stamp(back), URL: s.URL})
	}
	if noRoute > 0 {
		res.Notices = append(res.Notices, fmt.Sprintf("Se han descartado %d sesiones sin ruta confirmada.", noRoute))
	}
	res.Found = len(res.Sessions)
	if !p.All && res.Found > q.Limit {
		res.Sessions = res.Sessions[:q.Limit]
	}
	if len(res.Sessions) > 0 {
		res.Notices = append(res.Notices, "El fin es una estimación. Los enlaces de CarteleraCines.es pueden ser de afiliación.")
	}
	return res, nil
}
