import { useState, useRef, useEffect } from 'react';

interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  videoUrl?: string | null;
  chunks?: Array<{
    text: string;
    start_seconds: number;
    end_seconds: number;
    timestamped_url: string;
  }>;
  isLoading?: boolean;
}

interface StreamEvent {
  type: string;
  content?: string;
}

function extractYouTubeId(url: string): string | null {
  const patterns = [
    /(?:youtube\.com\/watch\?v=|youtu\.be\/|youtube\.com\/embed\/)([a-zA-Z0-9_-]{11})/,
    /^([a-zA-Z0-9_-]{11})$/
  ];
  for (const pattern of patterns) {
    const match = url.match(pattern);
    if (match) return match[1];
  }
  return null;
}

function extractVideoUrlFromChunks(chunks: Array<{youtube_url?: string; timestamped_url?: string}>): string | null {
  for (const chunk of chunks) {
    if (chunk.youtube_url) return chunk.youtube_url;
    if (chunk.timestamped_url) return chunk.timestamped_url;
  }
  return null;
}

function validateVideoUrl(videoUrl: string | null, chunks: Array<{youtube_url?: string}>): boolean {
  if (!videoUrl) return false;
  const currentId = extractYouTubeId(videoUrl);
  if (!currentId) return false;
  for (const chunk of chunks) {
    if (chunk.youtube_url) {
      const chunkId = extractYouTubeId(chunk.youtube_url);
      if (chunkId === currentId) return true;
    }
  }
  return false;
}

export default function NeonChatbot() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [currentVideoUrl, setCurrentVideoUrl] = useState<string | null>(null);
  const [currentTimestamp, setCurrentTimestamp] = useState<number>(0);
  const [showPlayer, setShowPlayer] = useState(false);
  const [videoInitialized, setVideoInitialized] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const sendMessage = async () => {
    if (!input.trim() || isLoading) return;
    
    const userMessage = input.trim();
    
    const userMsg: Message = {
      id: Date.now().toString(),
      role: 'user',
      content: userMessage,
      isLoading: false
    };
    
    setMessages(prev => [...prev, userMsg]);
    setInput('');
    setIsLoading(true);
    
    const loadingMessageId = (Date.now() + 1).toString();
    const loadingMessage: Message = {
      id: loadingMessageId,
      role: 'assistant',
      content: '',
      isLoading: true
    };
    setMessages(prev => [...prev, loadingMessage]);
    
    abortControllerRef.current = new AbortController();
    let currentContent = '';
    let videoUrl: string | null = null;
    let msgChunks: Array<{text: string; start_seconds: number; end_seconds: number; timestamped_url: string}> = [];
    
    // Add stream timeout protection (5 minutes)
    const STREAM_TIMEOUT_MS = 300000;
    const streamTimeout = setTimeout(() => {
      console.error('Stream timeout after 5 minutes - aborting');
      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
      }
    }, STREAM_TIMEOUT_MS);
    
    try {
      const response = await fetch('/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: userMessage,
          history: messages.map(m => ({ role: m.role, content: m.content }))
        }),
        signal: abortControllerRef.current.signal
      });
      
      if (!response.ok) throw new Error('Failed to get response');
      
      const reader = response.body?.getReader();
      if (!reader) throw new Error('No response body');
      
      const decoder = new TextDecoder();
      let buffer = '';  // Buffer for incomplete SSE lines across chunks
      let shouldStop = false;  // Flag to exit outer loop
      
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        
        const chunk = decoder.decode(value);
        buffer += chunk;  // Append chunk to buffer
        
        const lines = buffer.split('\n');
        
        // Keep the last line in buffer if chunk doesn't end with newline
        // This handles SSE events split across multiple TCP packets
        if (!chunk.endsWith('\n')) {
          buffer = lines.pop() || '';
        } else {
          buffer = '';
        }
        
        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;
          
          try {
            const event = JSON.parse(line.slice(6));
            
            // Handle error events
            if (event.type === 'error') {
              console.error('Backend error:', event.content);
              setMessages(prev => prev.map(msg => 
                msg.id === loadingMessageId 
                  ? { ...msg, content: `Error: ${event.content}`, isLoading: false }
                  : msg
              ));
              shouldStop = true;
              break;
            }
            
            if (event.type === 'progress_partial' || event.type === 'progress_commit') {
              currentContent = (event.content || currentContent);
              setMessages(prev => prev.map(msg => 
                msg.id === loadingMessageId 
                  ? { ...msg, content: currentContent, isLoading: true }
                  : msg
              ));
            }
            
            if (event.type === 'final') {
              let parsed: any = {};
              
              try {
                // Handle different content formats (string JSON, object, or null)
                if (typeof event.content === 'string' && event.content.trim()) {
                  parsed = JSON.parse(event.content);
                } else if (typeof event.content === 'object' && event.content !== null) {
                  parsed = event.content;
                } else {
                  console.warn('Final event has no content, using defaults');
                  parsed = { answer: '', chunks: [], video_url: null };
                }
              } catch (parseError) {
                console.error('Failed to parse final event content:', event.content, parseError);
                parsed = { 
                  answer: 'Error processing response. Please try again.', 
                  chunks: [], 
                  video_url: null 
                };
              }
              
              currentContent = parsed.answer || currentContent || 'Response received';
              videoUrl = parsed.video_url;  // Use video_url from state
              msgChunks = parsed.chunks || [];
              
              // Get timestamp from response
              const videoTimestamp = parsed.video_timestamp || 0;
              
              // Detect if this is initial video URL entry
              const isYouTubeUrl = /youtube.com|youtu.be/.test(userMessage);
              
              // If video_url is null, try to get it from chunks (which have the correct metadata)
              let resolvedVideoUrl = videoUrl;
              if (!resolvedVideoUrl && msgChunks.length > 0) {
                const fallbackUrl = extractVideoUrlFromChunks(msgChunks);
                if (fallbackUrl) resolvedVideoUrl = fallbackUrl;
              }
              
              // Validate the resolved video URL against chunks
              const isValidVideo = validateVideoUrl(resolvedVideoUrl, msgChunks);
              
              // If first time seeing video URL, just initialize (don't show player yet)
              if (isYouTubeUrl && !videoInitialized && resolvedVideoUrl) {
                setCurrentVideoUrl(resolvedVideoUrl);
                setCurrentTimestamp(videoTimestamp);
                setVideoInitialized(true);
              } else if (!isYouTubeUrl && resolvedVideoUrl && isValidVideo) {
                // For non-URL messages, only update if URL is valid (matches chunk metadata)
                setCurrentVideoUrl(resolvedVideoUrl);
              }
              
              // Show player only if user explicitly wants to watch.
              // Strip URLs from the message before checking keywords so that
              // youtube.com/watch?v=... doesnt falsely trigger hasVideoIntent.
              const messageWithoutUrls = userMessage.replace(/https?:\/\/\S+/gi, '');
              const hasVideoIntent = /\b(video|watch|play|display|show)\b/i.test(messageWithoutUrls);
              
              // Only show player if video URL validates against chunks
              if (isValidVideo && (parsed.show_video || hasVideoIntent)) {
                setCurrentVideoUrl(resolvedVideoUrl);
                setCurrentTimestamp(videoTimestamp);
                setShowPlayer(true);
                if (!videoInitialized) setVideoInitialized(true);
              }
              
              // Update message state with final content
              setMessages(prev => prev.map(msg => 
                msg.id === loadingMessageId 
                  ? { ...msg, content: currentContent, chunks: msgChunks, isLoading: false }
                  : msg
              ));
            }
            
            if (event.type === 'done' || event.type === 'final') {
              shouldStop = true;
              break;  // Break from for loop
            }
          } catch (parseError) {
            // Skip invalid JSON - likely an incomplete line from chunked SSE
            console.warn('Failed to parse SSE event line (likely incomplete):', line.substring(0, 100));
            continue;
          }
        }
        
        // Check if we should stop the outer while loop
        if (shouldStop) break;
      }
    } catch (error) {
      if ((error as Error).name !== 'AbortError') {
        console.error('Stream error:', error);
        setMessages(prev => prev.map(msg => 
          msg.id === loadingMessageId 
            ? { ...msg, content: 'Sorry, something went wrong. Please try again.', isLoading: false }
            : msg
        ));
      } else {
        // Handle timeout/abort
        console.warn('Stream aborted (likely timeout)');
        setMessages(prev => prev.map(msg => 
          msg.id === loadingMessageId 
            ? { ...msg, content: 'Request timed out. Please try again.', isLoading: false }
            : msg
        ));
      }
    } finally {
      clearTimeout(streamTimeout);  // Clear the timeout
      setIsLoading(false);
      abortControllerRef.current = null;
      
      // Mark that user has started a conversation (for Evaluate link visibility)
      localStorage.setItem('has_conversation', 'true');
      
      inputRef.current?.focus();
    }
  };
  
  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  return (
    <div className="min-h-screen bg-black text-white font-sans relative overflow-hidden">
      <div className="absolute inset-0 overflow-hidden pointer-events-none">
        <div className="absolute top-1/4 left-1/4 w-96 h-96 bg-red-500/10 rounded-full blur-3xl" />
        <div className="absolute bottom-1/4 right-1/4 w-96 h-96 bg-red-600/10 rounded-full blur-3xl" />
        <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[800px] h-[800px] bg-red-400/5 rounded-full blur-3xl" />
      </div>
      
      <div className="relative z-10 max-w-4xl mx-auto p-6 min-h-screen flex flex-col">
        <header className="text-center py-8 mb-4">
          <h1 className="text-4xl font-bold bg-gradient-to-r from-red-400 via-red-500 to-red-600 bg-clip-text text-transparent mb-2">
            YouTube Q&A Assistant
          </h1>
          <p className="text-gray-400">Share a YouTube URL and ask questions about its content</p>
        </header>

        {showPlayer && currentVideoUrl && extractYouTubeId(currentVideoUrl) && (
          <div className="mb-6 rounded-xl overflow-hidden border border-red-500/30 shadow-[0_0_30px_rgba(220,38,38,0.2)]">
            <iframe
              key={`${extractYouTubeId(currentVideoUrl)}-${currentTimestamp}`}
              width="100%"
              height="315"
              src={`https://www.youtube.com/embed/${extractYouTubeId(currentVideoUrl)}?start=${currentTimestamp}&autoplay=1&modestbranding=1&rel=0`}
              title="YouTube video player"
              allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
              allowFullScreen
              className="w-full"
            />
            <div className="flex justify-between items-center px-3 py-2 bg-red-900/30">
              <button 
                onClick={() => setShowPlayer(false)}
                className="text-xs text-gray-400 hover:text-white"
              >
                Hide Player
              </button>
              {currentTimestamp > 0 && (
                <span className="text-xs text-red-400">
                  Playing from {formatTime(currentTimestamp)}
                </span>
              )}
            </div>
          </div>
        )}

        {/* Thumbnail when video initialized but player hidden */}
        {videoInitialized && !showPlayer && currentVideoUrl && extractYouTubeId(currentVideoUrl) && (
          <div className="mb-6 rounded-xl overflow-hidden border border-red-500/20">
            <div className="relative">
              <img
                src={`https://img.youtube.com/vi/${extractYouTubeId(currentVideoUrl)}/hqdefault.jpg`}
                alt="Video thumbnail"
                className="w-full aspect-video object-cover"
              />
              <button 
                onClick={() => setShowPlayer(true)}
                className="absolute inset-0 flex items-center justify-center bg-black/50 hover:bg-black/60 transition-colors"
              >
                <div className="w-16 h-16 rounded-full bg-red-600 flex items-center justify-center shadow-lg">
                  <svg className="w-8 h-8 text-white ml-1" fill="currentColor" viewBox="0 0 24 24">
                    <path d="M8 5v14l11-7z"/>
                  </svg>
                </div>
              </button>
            </div>
            <div className="px-3 py-2 bg-red-900/20 text-center">
              <span className="text-xs text-red-400">Click to play video</span>
            </div>
          </div>
        )}

        <div className="flex-1 space-y-4 mb-6 overflow-y-auto max-h-[500px] pr-2 custom-scrollbar">
          {messages.length === 0 && (
            <div className="text-center text-gray-500 py-12">
              <div className="w-16 h-16 mx-auto mb-4 rounded-full border-2 border-dashed border-red-500/30 flex items-center justify-center">
                <svg className="w-8 h-8 text-red-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
                </svg>
              </div>
              <p>Start a conversation by sending a message</p>
              <p className="text-sm mt-2">Paste a YouTube URL to get started</p>
            </div>
          )}
          
          {messages.map((msg) => (
            <div
              key={msg.id}
              className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              <div
                className={`max-w-[80%] rounded-2xl px-5 py-3 ${
                  msg.role === 'user'
                    ? 'bg-gradient-to-r from-red-500/20 to-red-600/20 border border-red-500/30'
                    : 'bg-gradient-to-r from-red-500/10 to-red-500/10 border border-red-500/20'
                }`}
              >
                {msg.isLoading ? (
                  <div className="flex items-center gap-2">
                    <div className="flex gap-1">
                      <span className="w-2 h-2 bg-red-400 rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
                      <span className="w-2 h-2 bg-red-400 rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
                      <span className="w-2 h-2 bg-red-400 rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
                    </div>
                    <span className="text-red-400 text-sm">Thinking...</span>
                  </div>
                ) : (
                  <>
                    <p className="whitespace-pre-wrap leading-relaxed">{msg.content}</p>
                    
                    {msg.chunks && msg.chunks.length > 0 && (
                      <div className="mt-4 pt-4 border-t border-red-500/20">
                        <p className="text-xs text-red-400 mb-2">Sources:</p>
                        <div className="space-y-2">
                          {msg.chunks.slice(0, 3).map((chunk, idx) => (
                            <div key={idx} className="flex items-center gap-2">
                              <button
                                onClick={() => {
                                  const targetUrl = chunk.timestamped_url || currentVideoUrl;
                                  const targetId = extractYouTubeId(targetUrl);
                                  const currentId = extractYouTubeId(currentVideoUrl || '');
                                  if (targetId && targetId === currentId) {
                                    setCurrentTimestamp(chunk.start_seconds);
                                    setCurrentVideoUrl(targetUrl);
                                    setShowPlayer(true);
                                  }
                                }}
                                className="flex-shrink-0 w-8 h-8 flex items-center justify-center bg-red-600 hover:bg-red-500 rounded-full transition-colors"
                                title="Play from timestamp"
                              >
                                <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 24 24">
                                  <path d="M8 5v14l11-7z"/>
                                </svg>
                              </button>
                              <span className="text-xs text-red-400 font-mono">
                                {formatTime(chunk.start_seconds)}
                              </span>
                              <a
                                href={chunk.timestamped_url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="flex-1 text-sm text-red-400 hover:text-red-300 transition-colors truncate"
                              >
                                {chunk.text.substring(0, 60)}...
                              </a>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </>
                )}
              </div>
            </div>
          ))}
          <div ref={messagesEndRef} />
        </div>

        <div className="relative">
          <div className="absolute inset-0 bg-gradient-to-r from-red-500/20 via-red-600/20 to-red-500/20 rounded-2xl blur-xl" />
          <div className="relative flex items-center gap-3 bg-black/50 backdrop-blur-xl rounded-2xl border border-red-500/30 p-3">
            <input
              ref={inputRef}
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyPress={handleKeyPress}
              placeholder="Ask about the video or paste a YouTube URL..."
              className="flex-1 bg-transparent border-none outline-none text-white placeholder-gray-500 px-4"
              disabled={isLoading}
            />
            <button
              onClick={sendMessage}
              disabled={!input.trim() || isLoading}
              className="px-6 py-2.5 bg-gradient-to-r from-red-500 to-red-600 rounded-xl font-medium text-sm text-black disabled:opacity-50 disabled:cursor-not-allowed hover:opacity-90 transition-all hover:shadow-[0_0_20px_rgba(220,38,38,0.4)]"
            >
              Send
            </button>
          </div>
        </div>

        <footer className="text-center text-gray-600 text-xs mt-4">
          Powered by LangChain + Astro Islands
        </footer>
      </div>
    </div>
  );
}

function formatTime(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${mins}:${secs.toString().padStart(2, '0')}`;
}