// Package google implements the optional, explicitly requested read-only services.
package google

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"math"
	"net/http"
	"time"

	"github.com/mugar123/cines/internal/planes"
)

const calendarURL = "https://www.googleapis.com/calendar/v3/freeBusy"
const routesURL = "https://routes.googleapis.com/directions/v2:computeRoutes"

type Client struct {
	Token, MapsKey string
	Transport      http.RoundTripper
}

func httpClient(tr http.RoundTripper) *http.Client {
	return &http.Client{Transport: tr, Timeout: 10 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
}

func (c Client) post(ctx context.Context, endpoint string, headers map[string]string, body, target any) error {
	data, err := json.Marshal(body)
	if err != nil {
		return err
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, endpoint, bytes.NewReader(data))
	if err != nil {
		return err
	}
	req.Header.Set("Content-Type", "application/json")
	for k, v := range headers {
		req.Header.Set(k, v)
	}
	client := httpClient(c.Transport)
	res, err := client.Do(req)
	if err != nil {
		return fmt.Errorf("no se pudo acceder a %s", req.URL.Host)
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		return fmt.Errorf("%s devolvió HTTP %d. Comprueba permisos y cuota", req.URL.Host, res.StatusCode)
	}
	if err := json.NewDecoder(io.LimitReader(res.Body, 2<<20)).Decode(target); err != nil {
		return fmt.Errorf("datos no válidos de %s", req.URL.Host)
	}
	return nil
}

func (c Client) FreeBusy(ctx context.Context, from, to time.Time) ([]planes.Interval, error) {
	if c.Token == "" {
		token, err := accessToken(ctx, systemStore(), c.Transport)
		if err != nil {
			return nil, err
		}
		c.Token = token
	}
	body := map[string]any{"timeMin": from.UTC(), "timeMax": to.UTC(), "items": []map[string]string{{"id": "primary"}}}
	var result struct {
		Calendars map[string]struct {
			Errors []json.RawMessage
			Busy   *[]planes.Interval
		}
	}
	if err := c.post(ctx, calendarURL, map[string]string{"Authorization": "Bearer " + c.Token}, body, &result); err != nil {
		return nil, err
	}
	cal, ok := result.Calendars["primary"]
	// Some responses expand the "primary" alias to the account's calendar ID.
	// Only one calendar was requested, so a sole result is unambiguous.
	if !ok && len(result.Calendars) == 1 {
		for _, single := range result.Calendars {
			cal = single
			ok = true
		}
	}
	if !ok || len(cal.Errors) > 0 || cal.Busy == nil {
		return nil, fmt.Errorf("Google Calendar no confirmó la disponibilidad del calendario principal")
	}
	for _, b := range *cal.Busy {
		if b.Start.IsZero() || !b.End.After(b.Start) {
			return nil, fmt.Errorf("intervalo de calendario no válido")
		}
	}
	return *cal.Busy, nil
}

type step struct {
	StaticDuration string
	TransitDetails *struct {
		StopDetails struct{ ArrivalTime, DepartureTime time.Time }
	}
}

type route struct {
	Duration string
	Legs     []struct{ Steps []step }
}

// For scheduled transit the first/last walk and station times include the
// wait before boarding or the extra time from arriving early at the cinema.
func (r route) transit(at time.Time, inbound bool) (time.Duration, error) {
	var first, last time.Time
	var walk time.Duration
	for _, leg := range r.Legs {
		for _, s := range leg.Steps {
			if s.TransitDetails == nil {
				d, err := time.ParseDuration(s.StaticDuration)
				if err != nil || d < 0 {
					return 0, fmt.Errorf("falta el tiempo a pie del transbordo")
				}
				walk += d
				continue
			}
			stop := s.TransitDetails.StopDetails
			if stop.DepartureTime.IsZero() || !stop.ArrivalTime.After(stop.DepartureTime) {
				return 0, fmt.Errorf("horario de transporte incompleto")
			}
			if first.IsZero() {
				first = stop.DepartureTime.Add(-walk)
			}
			last = stop.ArrivalTime
			walk = 0
		}
	}
	if first.IsZero() {
		return 0, planes.ErrNoRoute
	}
	last = last.Add(walk)
	if inbound && !last.After(at) {
		return at.Sub(first), nil
	}
	if !inbound && !first.Before(at) {
		return last.Sub(at), nil
	}
	return 0, planes.ErrNoRoute
}

func (c Client) leg(ctx context.Context, from, to any, mode string, at time.Time, inbound bool) (int, error) {
	req := map[string]any{"origin": from, "destination": to, "travelMode": mode, "regionCode": "ES"}
	mask := "routes.duration"
	if mode == "TRANSIT" {
		mask += ",routes.legs.steps.staticDuration,routes.legs.steps.transitDetails.stopDetails.departureTime,routes.legs.steps.transitDetails.stopDetails.arrivalTime"
		if inbound {
			req["arrivalTime"] = at.UTC()
		} else {
			req["departureTime"] = at.UTC()
		}
	}
	var res struct{ Routes []route }
	if err := c.post(ctx, routesURL, map[string]string{"X-Goog-Api-Key": c.MapsKey, "X-Goog-FieldMask": mask}, req, &res); err != nil {
		return 0, err
	}
	if len(res.Routes) == 0 {
		return 0, planes.ErrNoRoute
	}
	r := res.Routes[0]
	if mode == "TRANSIT" {
		d, err := r.transit(at, inbound)
		if err != nil {
			return 0, err
		}
		return minutes(d)
	}
	d, err := time.ParseDuration(r.Duration)
	if err != nil {
		return 0, fmt.Errorf("ruta sin duración")
	}
	return minutes(d)
}

func minutes(d time.Duration) (int, error) {
	if d <= 0 || d > 10*time.Hour {
		return 0, fmt.Errorf("duración de ruta fuera del rango admitido")
	}
	return int(math.Ceil(d.Minutes())), nil
}

func (c Client) Travel(ctx context.Context, p planes.Place, cinema planes.Cinema, mode string, start, end time.Time) (planes.Trip, error) {
	var t planes.Trip
	if c.MapsKey == "" {
		return t, fmt.Errorf("falta CINES_MAPS_KEY para Google Routes. También puedes usar --ida y --vuelta")
	}
	lat, lon, err := planes.Coords(p.Coords)
	if err != nil {
		return t, err
	}
	origin := map[string]any{"location": map[string]any{"latLng": map[string]float64{"latitude": lat, "longitude": lon}}}
	destination := map[string]string{"address": cinema.Name + ", " + cinema.Address + ", " + cinema.City + ", España"}
	travel := map[string]string{"coche": "DRIVE", "pie": "WALK", "transporte": "TRANSIT"}[mode]
	t.Out, err = c.leg(ctx, origin, destination, travel, start, true)
	if err != nil {
		return t, fmt.Errorf("ida a %s: %w", cinema.Name, err)
	}
	t.Back, err = c.leg(ctx, destination, origin, travel, end, false)
	if err != nil {
		return t, fmt.Errorf("regreso de %s: %w", cinema.Name, err)
	}
	return t, nil
}
