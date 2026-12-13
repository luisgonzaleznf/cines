package cartelera

import (
	"context"
	"encoding/xml"
	"errors"
	"fmt"
	"io"
	"mime"
	"net/http"
	"strconv"
	"strings"
	"time"

	"github.com/mugar123/cines/internal/planes"
)

// Room describes the venue's facilities. It has no link to a particular screening.
type Room struct {
	Number   int    `json:"numero"`
	Capacity int    `json:"aforo"`
	Mobility string `json:"movilidad_reducida"`
	Sound    string `json:"sonido"`
}

var renoirVenues = map[int]struct{ city, name, slug string }{
	16988767: {"Madrid", "Cines Princesa", "cines-princesa"},
	16988768: {"Madrid", "Renoir Plaza de España", "renoir-plaza-de-espana"},
	16988769: {"Madrid", "Renoir Retiro", "renoir-retiro"},
	16750119: {"Barcelona", "Renoir Floridablanca", "renoir-floridablanca"},
}

const maxRoomsBytes = 128 << 10

// Rooms returns an empty source URL if the cinema has no known facilities page.
func Rooms(ctx context.Context, cine planes.Cinema) ([]Room, string, error) {
	return fetchRooms(ctx, cine, nil)
}

func fetchRooms(ctx context.Context, cine planes.Cinema, transport http.RoundTripper) ([]Room, string, error) {
	v, ok := renoirVenues[cine.ID]
	if !ok || !strings.EqualFold(strings.TrimSpace(cine.City), v.city) {
		return nil, "", nil
	}
	url := "https://www.cinesrenoir.com/cine/" + v.slug + "/salas/"
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	if err != nil {
		return nil, url, err
	}
	req.Header.Set("User-Agent", "CINES/"+planes.Version+" (+https://github.com/mugar123/cines)")
	req.Header.Set("Accept", "text/html")
	client := http.Client{
		Transport:     transport,
		Timeout:       5 * time.Second,
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
	}
	resp, err := client.Do(req)
	if err != nil {
		return nil, url, fmt.Errorf("consulta de salas de Renoir: %w", err)
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return nil, url, fmt.Errorf("salas de Renoir: HTTP %d", resp.StatusCode)
	}
	if typ, _, err := mime.ParseMediaType(resp.Header.Get("Content-Type")); err != nil || typ != "text/html" {
		return nil, url, errRoomFormat
	}
	body, err := io.ReadAll(io.LimitReader(resp.Body, maxRoomsBytes+1))
	if err != nil {
		return nil, url, fmt.Errorf("lectura de salas de Renoir: %w", err)
	}
	if len(body) > maxRoomsBytes {
		return nil, url, errRoomFormat
	}
	rooms, err := parseRooms(string(body), v.name)
	return rooms, url, err
}

var errRoomFormat = errors.New("formato inesperado de las salas de Renoir")

// The endpoint returns sibling divs, one per room. Normalize the small subset
// of HTML used in the notes before decoding the whole fragment strictly.
func parseRooms(body, venue string) ([]Room, error) {
	// Two Princesa rooms omit the closing tag of a decorative laptop icon.
	body = strings.NewReplacer("<br>", " ", "<br/>", " ", "<br />", " ", "<p>", " ", "</p>", " ",
		`<i class="fa fa-laptop"></td>`, "</td>").Replace(body)
	var page struct {
		Blocks []struct {
			Headers []struct {
				Title string `xml:",chardata"`
				Venue string `xml:"span"`
			} `xml:"h5"`
			Tables []struct {
				Rows []struct {
					Cells []struct {
						Text   string     `xml:",chardata"`
						Nested []struct{} `xml:",any"`
					} `xml:"td"`
				} `xml:"tbody>tr"`
			} `xml:"div>div>table"`
		} `xml:"div"`
	}
	d := xml.NewDecoder(strings.NewReader("<rooms>" + body + "</rooms>"))
	d.Entity = xml.HTMLEntity
	if d.Decode(&page) != nil || len(page.Blocks) == 0 {
		return nil, errRoomFormat
	}
	if _, err := d.Token(); err != io.EOF {
		return nil, errRoomFormat
	}
	var rooms []Room
	seen := map[int]bool{}
	for _, block := range page.Blocks {
		if len(block.Headers) != 1 || len(block.Tables) != 1 {
			return nil, errRoomFormat
		}
		h := block.Headers[0]
		n, err := strconv.Atoi(strings.TrimPrefix(strings.TrimSpace(h.Title), "Sala "))
		if err != nil || n < 1 || seen[n] || strings.TrimSpace(h.Title) != "Sala "+strconv.Itoa(n) || strings.TrimSpace(h.Venue) != venue {
			return nil, errRoomFormat
		}
		seen[n] = true
		fields := map[string]string{}
		for _, row := range block.Tables[0].Rows {
			c := row.Cells
			if len(c) != 3 || len(c[1].Nested) != 0 || len(c[2].Nested) != 0 {
				return nil, errRoomFormat
			}
			key := strings.TrimSpace(c[1].Text)
			if _, dup := fields[key]; dup {
				return nil, errRoomFormat
			}
			fields[key] = strings.Join(strings.Fields(c[2].Text), " ")
		}
		capacity, err := strconv.Atoi(fields["Aforo"])
		mobility, sound := fields["Personas con movilidad reducida"], fields["Sonido"]
		if err != nil || capacity < 1 || mobility == "" || sound == "" {
			return nil, errRoomFormat
		}
		rooms = append(rooms, Room{Number: n, Capacity: capacity, Mobility: mobility, Sound: sound})
	}
	return rooms, nil
}
