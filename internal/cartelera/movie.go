package cartelera

import (
	"context"
	"encoding/json"
	"fmt"
	"html"
	"regexp"
	"strconv"
	"strings"
	"time"

	"github.com/mugar123/cines/internal/planes"
)

// Movie is a whitelisted subset of a public catalogue record.
type Movie struct {
	Source    string `json:"fuente"`
	ID        int    `json:"pelicula_id"`
	Title     string `json:"titulo"`
	Original  string `json:"titulo_original,omitempty"`
	Year      int    `json:"anio,omitempty"`
	Country   string `json:"pais,omitempty"`
	Minutes   int    `json:"duracion_min,omitempty"`
	Release   string `json:"fecha_estreno,omitempty"`
	Summary   string `json:"sinopsis,omitempty"`
	Directors string `json:"direccion,omitempty"`
	Cast      string `json:"reparto,omitempty"`
	Genres    string `json:"generos,omitempty"`
	Age       string `json:"calificacion,omitempty"`
}

var tag = regexp.MustCompile(`<[^>]*>`)

func plain(s string) string {
	s = html.UnescapeString(tag.ReplaceAllString(s, " "))
	return strings.Join(strings.Fields(clean(s)), " ")
}

func (c *Client) Movie(ctx context.Context, title string) (Movie, error) {
	var d struct {
		filmData
		Country   string          `json:"pais"`
		Summary   string          `json:"sinopsis"`
		Directors string          `json:"directores_texto"`
		Cast      string          `json:"actores_texto"`
		Genres    string          `json:"generos_texto"`
		Age       json.RawMessage `json:"calificacion"`
	}
	if err := c.call(ctx, "get_movie_details", map[string]any{"pelicula": title}, &d); err != nil {
		return Movie{}, err
	}
	key := planes.Key(title)
	if key == "" || (key != planes.Key(d.Title) && key != planes.Key(d.Original)) {
		return Movie{}, fmt.Errorf("la ficha devuelta no coincide. Prueba con el título completo en castellano o en versión original")
	}
	if d.ID <= 0 || planes.Key(d.Title) == "" {
		return Movie{}, fmt.Errorf("%w: ficha sin identificar", ErrSchema)
	}
	listing := d.session(slot{})
	m := Movie{Source: planes.SourceName, ID: d.ID, Title: listing.Title, Original: listing.Original, Year: listing.Year, Minutes: listing.Minutes, Country: plain(d.Country), Summary: plain(d.Summary), Directors: plain(d.Directors), Cast: plain(d.Cast), Genres: plain(d.Genres)}
	if _, err := time.Parse(time.DateOnly, d.Release); err == nil {
		m.Release = d.Release
	}
	if err := json.Unmarshal(d.Age, &m.Age); err != nil {
		if n, err := strconv.Atoi(string(d.Age)); err == nil && n >= 0 {
			m.Age = strconv.Itoa(n)
		}
	}
	m.Age = plain(m.Age)
	return m, nil
}

func (Demo) Movie(_ context.Context, title string) (Movie, error) {
	const source = "Demostración ficticia en Madrid"
	switch planes.Key(title) {
	case "la ultima orbita", "the last orbit":
		return Movie{Source: source, ID: 10, Title: "La última órbita", Original: "The Last Orbit", Year: 2026, Minutes: 108, Summary: "Una tripulación tiene una noche para volver a la Tierra.", Directors: "Inés Vela", Cast: "Álex Sol, Noa Mar", Genres: "Ciencia ficción"}, nil
	case "hotel bruma":
		return Movie{Source: source, ID: 11, Title: "Hotel Bruma", Year: 2026, Minutes: 92, Summary: "Dos viajeros investigan una desaparición en un hotel.", Genres: "Misterio"}, nil
	default:
		return Movie{}, fmt.Errorf("película no incluida en la demostración")
	}
}

func (d Demo) Releases(ctx context.Context, city, first, last string) ([]planes.Listing, error) {
	var result []planes.Listing
	day, err := time.Parse(time.DateOnly, first)
	if err != nil {
		return nil, err
	}
	for ; day.Format(time.DateOnly) <= last; day = day.AddDate(0, 0, 1) {
		rows, err := d.Listings(ctx, city, day.Format(time.DateOnly), "", true)
		if err != nil {
			return nil, err
		}
		for _, row := range rows {
			row.Release = first
			result = append(result, row)
		}
	}
	return result, nil
}
