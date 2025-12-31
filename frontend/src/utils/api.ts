// API URL detection utility

/**
 * Get the API URL for the backend service
 * Uses multiple fallback mechanisms to ensure we connect to the right backend
 */
export function getApiUrl(): string {
  // First try: environment variable (should work in production)
  if (process.env.NEXT_PUBLIC_API_URL) {
    console.log('Using NEXT_PUBLIC_API_URL:', process.env.NEXT_PUBLIC_API_URL);
    return process.env.NEXT_PUBLIC_API_URL;
  }

  // Second try: check if we're running on Railway and detect backend URL
  if (typeof window !== 'undefined') {
    const hostname = window.location.hostname;
    
    // If we're on Railway frontend, try to construct backend URL
    if (hostname.includes('railway.app') || hostname.includes('up.railway.app')) {
      // For Railway, typically the backend service follows a pattern
      // frontend: frontend-production-xxxx.up.railway.app
      // backend: backend-production-xxxx.up.railway.app
      if (hostname.includes('frontend-production-')) {
        const backendUrl = hostname.replace('frontend-production-', 'backend-production-');
        const detectedUrl = `https://${backendUrl}`;
        console.log('Detected Railway backend URL:', detectedUrl);
        return detectedUrl;
      }
    }
  }

  // Third try: hardcoded Railway URL (based on current deployment)
  const knownRailwayUrl = 'https://backend-production-1b94.up.railway.app';
  console.log('Using known Railway URL:', knownRailwayUrl);
  return knownRailwayUrl;

  // Final fallback: localhost for development
  // console.log('Falling back to localhost for development');
  // return 'http://localhost:8000';
}

/**
 * Make an API request with automatic URL detection
 */
export async function apiRequest(endpoint: string, options?: RequestInit): Promise<Response> {
  const apiUrl = getApiUrl();
  const fullUrl = `${apiUrl}${endpoint}`;
  
  console.log('Making API request to:', fullUrl);
  
  return fetch(fullUrl, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options?.headers,
    },
  });
}