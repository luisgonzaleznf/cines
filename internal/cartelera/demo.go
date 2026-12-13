package cartelera

import (
	"context"

	"github.com/mugar123/cines/internal/planes"
)

// Demo never reads a remote service. All titles and cinemas are fictitious.
type Demo struct{}

func (Demo) Nearby(context.Context, planes.Place) ([]planes.Cinema, error) {
	return []planes.Cinema{
		{ID: 1, Name: "Cine Alameda", Address: "Plaza del Bosque, 2", Postcode: "28001", City: "Madrid", KM: 0.8},
		{ID: 2, Name: "Salas Mirador", Address: "Calle del Viento, 3", Postcode: "28002", City: "Madrid", KM: 2.4},
	}, nil
}

func (Demo) Listings(_ context.Context, _, day, title string, releases bool) ([]planes.Listing, error) {
	all := []planes.Listing{
		{FilmID: 10, CinemaID: 1, Title: "La última órbita", Original: "The Last Orbit", Year: 2026, Minutes: 108, Date: day, Hour: "18:15:00", Version: "VOSE · Dolby Atmos"},
		{FilmID: 10, CinemaID: 2, Title: "La última órbita", Original: "The Last Orbit", Year: 2026, Minutes: 108, Date: day, Hour: "20:30:00", Version: "VOSE · IMAX"},
		{FilmID: 11, CinemaID: 2, Title: "Hotel Bruma", Year: 2026, Minutes: 92, Date: day, Hour: "21:05:00", Version: "Doblada · 4DX"},
		{FilmID: 10, CinemaID: 1, Title: "La última órbita", Original: "The Last Orbit", Year: 2026, Minutes: 108, Date: day, Hour: "22:40:00", Version: "VOSE"},
	}
	var result []planes.Listing
	for _, s := range all {
		if releases && s.FilmID != 10 {
			continue
		}
		if title == "" || planes.Key(s.Title) == planes.Key(title) || planes.Key(s.Original) == planes.Key(title) {
			result = append(result, s)
		}
	}
	return result, nil
}
