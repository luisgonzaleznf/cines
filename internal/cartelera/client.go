// Package cartelera adapts CarteleraCines.es' public read-only MCP.
package cartelera

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"regexp"
	"strconv"
	"strings"
	"time"
	"unicode"

	"github.com/modelcontextprotocol/go-sdk/mcp"

	"github.com/mugar123/cines/internal/planes"
)

const endpoint = "https://www.carteleracines.es/mcp_server.php"

var ErrUpstream = errors.New("error de cartelera")
var ErrSchema = errors.New("formato de cartelera inesperado")

type session interface {
	CallTool(context.Context, *mcp.CallToolParams) (*mcp.CallToolResult, error)
	Close() error
}

type Client struct{ session session }

func Connect(ctx context.Context) (*Client, error) {
	client := mcp.NewClient(&mcp.Implementation{Name: "cines-cli", Version: planes.Version}, &mcp.ClientOptions{Capabilities: &mcp.ClientCapabilities{}})
	session, err := client.Connect(ctx, &mcp.StreamableClientTransport{
		Endpoint: endpoint, DisableStandaloneSSE: true, MaxRetries: -1,
		HTTPClient: &http.Client{Timeout: 15 * time.Second},
	}, nil)
	if err != nil {
		return nil, fmt.Errorf("%w: conexión con CarteleraCines.es: %w", ErrUpstream, err)
	}
	return &Client{session}, nil
}

func (c *Client) Close() { _ = c.session.Close() }

func (c *Client) call(ctx context.Context, name string, args map[string]any, target any) error {
	res, err := c.session.CallTool(ctx, &mcp.CallToolParams{Name: name, Arguments: args})
	if err != nil {
		return fmt.Errorf("%w: CarteleraCines.es (%s): %w", ErrUpstream, name, err)
	}
	if res.IsError || len(res.Content) == 0 {
		return fmt.Errorf("%w: CarteleraCines.es no pudo resolver %s. Revisa la localidad, el título y la fecha", ErrUpstream, name)
	}
	txt, ok := res.Content[0].(*mcp.TextContent)
	if !ok {
		return fmt.Errorf("%w: respuesta sin texto de %s", ErrSchema, name)
	}
	var envelope struct {
		OK   bool            `json:"ok"`
		Data json.RawMessage `json:"data"`
	}
	if err := json.Unmarshal([]byte(txt.Text), &envelope); err != nil {
		return fmt.Errorf("%w: formato no válido en %s: %w", ErrSchema, name, err)
	}
	if !envelope.OK || len(envelope.Data) == 0 || string(envelope.Data) == "null" {
		return fmt.Errorf("%w: sin respuesta válida para %s. Comprueba la localidad y el título", ErrUpstream, name)
	}
	if err := json.Unmarshal(envelope.Data, target); err != nil {
		return fmt.Errorf("%w: datos inesperados en %s: %w", ErrSchema, name, err)
	}
	return nil
}

func clean(s string) string {
	return strings.TrimSpace(strings.Map(func(r rune) rune {
		if unicode.IsControl(r) {
			return ' '
		}
		return r
	}, s))
}

func (c *Client) Nearby(ctx context.Context, p planes.Place) ([]planes.Cinema, error) {
	args := map[string]any{"radio_km": p.Radius, "limit": 50}
	if p.Coords != "" {
		lat, lon, err := planes.Coords(p.Coords)
		if err != nil {
			return nil, err
		}
		args["lat"], args["lng"] = lat, lon
	} else {
		args["localidad"] = p.City
	}
	var raw []struct {
		ID       int      `json:"id"`
		Name     string   `json:"nombre"`
		Address  string   `json:"direccion"`
		City     string   `json:"localidad_nombre"`
		Postcode any      `json:"codigo_postal"`
		KM       *float64 `json:"distancia_km"`
	}
	if err := c.call(ctx, "find_nearby_cines", args, &raw); err != nil {
		return nil, err
	}
	list := []planes.Cinema{}
	for _, v := range raw {
		v.Name, v.City = clean(v.Name), clean(v.City)
		if v.KM == nil || *v.KM > p.Radius || *v.KM < 0 || v.ID <= 0 || v.Name == "" || v.City == "" {
			continue
		}
		code := ""
		if v.Postcode != nil {
			code = clean(fmt.Sprint(v.Postcode))
		}
		list = append(list, planes.Cinema{ID: v.ID, Name: v.Name, City: v.City, Address: clean(v.Address), Postcode: code, KM: *v.KM})
	}
	return list, nil
}

// The batch and title endpoints use different shapes and sometimes return
// an empty JSON array where a map of cinemas normally appears.
type filmData struct {
	ID       int             `json:"id"`
	Title    string          `json:"titulo"`
	Original string          `json:"titulo_original"`
	Year     json.Number     `json:"ano"`
	Release  string          `json:"fecha_estreno"`
	Duration json.Number     `json:"duracion"`
	Cinemas  json.RawMessage `json:"cines"`
}

type slot struct {
	CinemaID int    `json:"id_cine"`
	Date     string `json:"fecha"`
	Time     string `json:"hora"`
	Version  string `json:"version"`
	URL      string `json:"urlticket"`
}

// Match the complete provider URL, including its origin. Never pass arbitrary
// query strings, escaped path segments or fragments to a system opener.
var ticketLink = regexp.MustCompile(`^https://www\.carteleracines\.es/tickets/click/[a-zA-Z0-9_-]+(/[a-zA-Z0-9_-]+)*/?$`)

func ValidTicket(link string) bool { return ticketLink.MatchString(link) }

func (f filmData) session(s slot) planes.Listing {
	minutes, _ := strconv.Atoi(string(f.Duration))
	year, _ := strconv.Atoi(string(f.Year))
	if year == 0 && len(f.Release) >= 4 {
		year, _ = strconv.Atoi(f.Release[:4])
	}
	if minutes <= 0 || minutes > 1440 {
		minutes = 0
	}
	link := ""
	if ValidTicket(s.URL) {
		link = s.URL
	}
	return planes.Listing{FilmID: f.ID, Title: clean(f.Title), Release: clean(f.Release), Original: clean(f.Original), Year: year, Minutes: minutes, CinemaID: s.CinemaID, Version: clean(s.Version), Date: s.Date, Hour: s.Time, URL: link}
}

func (c *Client) Listings(ctx context.Context, city, day, film string, releases bool) ([]planes.Listing, error) {
	return c.listings(ctx, city, day, day, film, releases)
}

// Releases fetches a complete window in one request per municipality.
func (c *Client) Releases(ctx context.Context, city, first, last string) ([]planes.Listing, error) {
	return c.listings(ctx, city, first, last, "", true)
}

func (c *Client) listings(ctx context.Context, city, first, last, film string, releases bool) ([]planes.Listing, error) {
	args := map[string]any{"localidad": city, "fecha_inicio": first, "fecha_fin": last}
	var out []planes.Listing
	if film != "" {
		args["pelicula"] = film
		var payload struct {
			Film  filmData `json:"pelicula"`
			Slots []slot   `json:"sesiones"`
		}
		if err := c.call(ctx, "find_movie_showtimes", args, &payload); err != nil {
			return nil, err
		}
		if payload.Slots == nil {
			return nil, fmt.Errorf("%w: respuesta sin lista de sesiones para el título", ErrSchema)
		}
		if len(payload.Slots) > 0 {
			key := planes.Key(film)
			if key == "" || (key != planes.Key(payload.Film.Title) && key != planes.Key(payload.Film.Original)) {
				return nil, fmt.Errorf("el título devuelto no coincide con la búsqueda. Prueba con el título completo o consulta la cartelera")
			}
		}
		for _, s := range payload.Slots {
			if s.CinemaID <= 0 {
				return nil, fmt.Errorf("%w: sesión sin identificador de cine válido", ErrSchema)
			}
			out = append(out, payload.Film.session(s))
		}
		return out, nil
	}
	if releases {
		args["solo_estrenos"] = true
	}
	var payload struct {
		Films []filmData `json:"peliculas"`
	}
	if err := c.call(ctx, "get_cartelera_localidad", args, &payload); err != nil {
		return nil, err
	}
	if payload.Films == nil {
		return nil, fmt.Errorf("%w: respuesta sin lista de películas para la localidad", ErrSchema)
	}
	for _, f := range payload.Films {
		if len(f.Cinemas) == 0 || string(f.Cinemas) == "null" {
			return nil, fmt.Errorf("%w: película sin lista de cines", ErrSchema)
		}
		if f.Cinemas[0] == '[' {
			var empty []json.RawMessage
			if err := json.Unmarshal(f.Cinemas, &empty); err != nil || len(empty) != 0 {
				return nil, fmt.Errorf("%w: lista de cines inesperada", ErrSchema)
			}
			continue
		}
		var cinemas map[string]struct {
			ID    int    `json:"id"`
			Slots []slot `json:"sesiones"`
		}
		if err := json.Unmarshal(f.Cinemas, &cinemas); err != nil {
			return nil, fmt.Errorf("%w: cines inesperados: %w", ErrSchema, err)
		}
		for _, cinema := range cinemas {
			for _, s := range cinema.Slots {
				if cinema.ID <= 0 || (s.CinemaID != 0 && s.CinemaID != cinema.ID) {
					return nil, fmt.Errorf("%w: identificadores de cine incoherentes en la cartelera", ErrSchema)
				}
				s.CinemaID = cinema.ID
				out = append(out, f.session(s))
			}
		}
	}
	return out, nil
}
