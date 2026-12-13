package cartelera

import (
	"errors"
	"io"
	"net/http"
	"strings"
	"testing"

	"github.com/mugar123/cines/internal/planes"
)

const sampleRoom = `<div><h5>Sala 1<span>Renoir Retiro</span> </h5><div><div>
<table><tbody>
<tr><td><i></i></td><td>Sonido</td><td>Estéreo</td></tr>
<tr><td></td><td>Personas con movilidad reducida</td><td><p>Accesible&nbsp;por<br>ascensor</p></td></tr>
<tr><td></td><td>Aforo</td><td>86</td></tr>
<tr><td><i class="fa fa-laptop"></td><td>HDMI</td><td>Sí</td></tr>
</tbody></table></div></div></div>`

func TestParseRooms(t *testing.T) {
	second := strings.NewReplacer("Sala 1", "Sala 2", "<p>Accesible&nbsp;por<br>ascensor</p>", "No accesible").Replace(sampleRoom)
	got, err := parseRooms(sampleRoom+second, "Renoir Retiro")
	if err != nil || len(got) != 2 || got[0] != (Room{1, 86, "Accesible por ascensor", "Estéreo"}) || got[1].Number != 2 || got[1].Mobility != "No accesible" {
		t.Fatalf("%+v, %v", got, err)
	}
	for _, bad := range []string{"", "<html/>", sampleRoom + sampleRoom, sampleRoom + "<div>", strings.Replace(second, "Retiro", "Otro", 1), strings.Replace(second, "86", "0", 1), strings.Replace(second, "Sonido", "Aforo", 1), strings.Replace(second, "No accesible", "", 1), strings.Replace(second, "No", "<b>No</b>", 1)} {
		if got, err := parseRooms(bad, "Renoir Retiro"); got != nil || err == nil {
			t.Fatalf("aceptó %q: %+v", bad, got)
		}
	}
}

type roomTransport func(*http.Request) (*http.Response, error)

func (f roomTransport) RoundTrip(req *http.Request) (*http.Response, error) { return f(req) }

func TestRoomsSource(t *testing.T) {
	for _, cine := range []planes.Cinema{{ID: 16988769, City: "Barcelona"}, {ID: 1, City: "Madrid", Name: "Renoir Retiro"}} {
		got, url, err := fetchRooms(t.Context(), cine, roomTransport(func(*http.Request) (*http.Response, error) {
			t.Fatal("consulta sin fuente")
			return nil, nil
		}))
		if got != nil || url != "" || err != nil {
			t.Fatalf("%v %q %v", got, url, err)
		}
	}
	const source = "https://www.cinesrenoir.com/cine/renoir-retiro/salas/"
	cine := planes.Cinema{ID: 16988769, City: " MADRID ", Name: "https://example.invalid/"}
	for _, tc := range []struct {
		status    int
		typ, body string
		wantOK    bool
	}{
		{200, "text/html; charset=utf-8", sampleRoom, true},
		{302, "text/html", sampleRoom, false},
		{500, "text/html", sampleRoom, false},
		{200, "text/plain", sampleRoom, false},
		{200, "text/html", sampleRoom + strings.Repeat(" ", maxRoomsBytes), false},
		{200, "text/html", "<div></div>", false},
		{0, "", "", false},
	} {
		calls := 0
		got, url, err := fetchRooms(t.Context(), cine, roomTransport(func(req *http.Request) (*http.Response, error) {
			calls++
			if req.URL.String() != source || req.Method != "GET" {
				t.Fatalf("petición inesperada: %v", req.URL)
			}
			if _, ok := req.Context().Deadline(); !ok {
				t.Fatal("sin plazo")
			}
			if tc.status == 0 {
				return nil, errors.New("sin conexión")
			}
			return &http.Response{StatusCode: tc.status, Header: http.Header{"Content-Type": {tc.typ}, "Location": {"https://example.invalid/"}}, Body: io.NopCloser(strings.NewReader(tc.body))}, nil
		}))
		if calls != 1 || url != source || (err == nil) != tc.wantOK || (got != nil) != tc.wantOK {
			t.Fatalf("HTTP %d: %+v %q %v", tc.status, got, url, err)
		}
	}
}
