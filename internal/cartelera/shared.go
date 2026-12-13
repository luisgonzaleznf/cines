package cartelera

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"sync"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
)

// Shared opens the upstream connection on the first public query. The caller
// owns one instance per stdio process, never shared across local clients.
func Shared() *Client {
	return &Client{session: &sharedSession{open: func(ctx context.Context) (session, error) {
		c, err := Connect(ctx)
		if err != nil {
			return nil, err
		}
		return c.session, nil
	}, now: time.Now}}
}

type cachedReply struct {
	until time.Time
	text  string
}

type sharedSession struct {
	mu      sync.Mutex
	open    func(context.Context) (session, error)
	now     func() time.Time
	remote  session
	replies map[[32]byte]cachedReply
}

func (s *sharedSession) Close() error {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.replies = nil
	if s.remote == nil {
		return nil
	}
	err := s.remote.Close()
	s.remote = nil
	return err
}

// All calls to this upstream are public lookups. Keep small, successful
// text replies only. Never cache Google responses, local filters or watchlists.
func (s *sharedSession) CallTool(ctx context.Context, p *mcp.CallToolParams) (*mcp.CallToolResult, error) {
	raw, err := json.Marshal(p)
	if err != nil {
		return nil, err
	}
	key := sha256.Sum256(raw)
	s.mu.Lock()
	defer s.mu.Unlock()
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	now := s.now()
	for k, r := range s.replies {
		if !now.Before(r.until) {
			delete(s.replies, k)
		}
	}
	if r, ok := s.replies[key]; ok {
		return &mcp.CallToolResult{Content: []mcp.Content{&mcp.TextContent{Text: r.text}}}, nil
	}
	if s.remote == nil {
		s.remote, err = s.open(ctx)
		if err != nil {
			return nil, err
		}
	}
	result, err := s.remote.CallTool(ctx, p)
	if err != nil {
		_ = s.remote.Close()
		s.remote = nil
		return nil, err
	}
	if !result.IsError && len(result.Content) == 1 {
		if content, ok := result.Content[0].(*mcp.TextContent); ok && len(content.Text) <= 2<<20 {
			var response struct {
				OK bool `json:"ok"`
			}
			if json.Unmarshal([]byte(content.Text), &response) == nil && response.OK {
				if s.replies == nil || len(s.replies) >= 12 {
					s.replies = make(map[[32]byte]cachedReply)
				}
				s.replies[key] = cachedReply{until: s.now().Add(30 * time.Second), text: content.Text}
			}
		}
	}
	return result, nil
}
