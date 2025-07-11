#!/usr/bin/env python3
import http.server
import socketserver
import json
import os # Import os for environment variable check
import requests # Import the requests library for making HTTP requests

# Define the port the server will listen on.
# You can change this to any available port.
PORT = 8000

# --- Slack Webhook Configuration ---
# IMPORTANT: Replace this with your actual Slack incoming webhook URL.
SLACK_WEBHOOK_URL = "YOUR_SLACK_WEBHOOK_URL_HERE" 

# --- Output Configuration ---
# Set to True to include the "Raw Spot Text" field in Slack messages, False to exclude it.
INCLUDE_RAW_SPOT_TEXT = False 

class JSONHandler(http.server.BaseHTTPRequestHandler):
    """
    A custom HTTP request handler that processes POST requests
    containing JSON data, specifically for HamAlert, and sends to Slack.
    """

    def _set_headers(self, status_code=200, content_type='application/json'):
        """
        Sets the standard HTTP response headers.
        :param status_code: The HTTP status code to send (e.g., 200 for OK, 400 for Bad Request).
        :param content_type: The Content-Type header for the response.
        """
        self.send_response(status_code)
        self.send_header('Content-type', content_type)
        self.end_headers()

    def do_GET(self):
        """
        Handles GET requests. For this example, we'll just return a simple message.
        """
        self._set_headers(status_code=200, content_type='text/html')
        self.wfile.write(b"<html><body><h1>Python HTTP Server is running!</h1>")
        self.wfile.write(b"<p>This server processes HamAlert JSON and sends it to Slack.</p>")
        self.wfile.write(b"<p>Send a POST request with JSON to this server (e.g., to /).</p>")
        self.wfile.write(b"</body></html>")

    def do_POST(self):
        """
        Handles incoming POST requests.
        It expects the request body to be JSON (from HamAlert) and sends it to Slack.
        """
        try:
            # Get the content length from the request headers
            content_length = int(self.headers['Content-Length'])
            
            # Read the raw data from the request body
            post_data = self.rfile.read(content_length)
            
            # Decode the bytes to a UTF-8 string
            decoded_data = post_data.decode('utf-8')
            
            print(f"\n--- Received POST Request ---")
            print(f"Path: {self.path}")
            print(f"Headers:\n{self.headers}")
            print(f"Raw Body:\n{decoded_data}")

            # Attempt to parse the decoded string as JSON
            hamalert_payload = json.loads(decoded_data)
            
            print("\nParsed HamAlert JSON Data:")
            print(json.dumps(hamalert_payload, indent=4))
            print("---------------------------\n")

            # --- Process HamAlert data and send to Slack ---
            if SLACK_WEBHOOK_URL == "YOUR_SLACK_WEBHOOK_URL_HERE":
                print("Error: Slack Webhook URL not configured. Please update SLACK_WEBHOOK_URL.")
                self._set_headers(status_code=500, content_type='text/plain')
                self.wfile.write(b"Server error: Slack Webhook URL not configured.")
                return

            # Extract relevant information from HamAlert payload
            full_callsign = hamalert_payload.get("fullCallsign", "N/A")
            frequency = hamalert_payload.get("frequency", "N/A")
            band = hamalert_payload.get("band", "N/A")
            mode = hamalert_payload.get("mode", "N/A")
            time = hamalert_payload.get("time", "N/A")
            spotter = hamalert_payload.get("spotter", "N/A")
            comment = hamalert_payload.get("comment", "No comment")
            raw_text = hamalert_payload.get("rawText", "No raw text")
            source = hamalert_payload.get("source", "N/A") # Extract the source

            # Prepare fields for Slack message
            slack_fields = [
                {
                    "title": "Callsign",
                    "value": full_callsign,
                    "short": True
                },
                {
                    "title": "Frequency",
                    "value": f"{frequency} ({band})",
                    "short": True
                },
                {
                    "title": "Mode",
                    "value": mode,
                    "short": True
                },
                {
                    "title": "Time",
                    "value": time,
                    "short": True
                },
                {
                    "title": "Spotter",
                    "value": spotter,
                    "short": True
                },
                {
                    "title": "Source",
                    "value": source,
                    "short": True
                },
                {
                    "title": "Comment",
                    "value": comment,
                    "short": False
                }
            ]

            # Conditionally add raw_text based on INCLUDE_RAW_SPOT_TEXT and if it's not the default "No raw text"
            if INCLUDE_RAW_SPOT_TEXT and raw_text != "No raw text":
                slack_fields.append({
                    "title": "Raw Spot Text",
                    "value": raw_text,
                    "short": False
                })

            # Construct Slack message payload
            slack_message = {
                "text": f"New HamAlert Spot! :radio:",
                "attachments": [
                    {
                        "color": "#36a64f", # Green color for success
                        "fields": slack_fields, # Use the prepared list of fields
                        "footer": "HamAlert Integration"
                    }
                ]
            }

            # Send message to Slack
            slack_response = requests.post(
                SLACK_WEBHOOK_URL,
                data=json.dumps(slack_message),
                headers={'Content-Type': 'application/json'}
            )

            if slack_response.status_code == 200:
                print("Successfully sent message to Slack.")
                self._set_headers(status_code=200)
                response_message = {"status": "success", "message": "HamAlert data received and sent to Slack."}
                self.wfile.write(json.dumps(response_message).encode('utf-8'))
            else:
                print(f"Failed to send message to Slack. Status Code: {slack_response.status_code}, Response: {slack_response.text}")
                self._set_headers(status_code=500, content_type='text/plain')
                self.wfile.write(f"Failed to send message to Slack. Error: {slack_response.text}".encode('utf-8'))

        except KeyError:
            print("Error: 'Content-Length' header missing in POST request.")
            self._set_headers(status_code=411, content_type='text/plain') # Length Required
            self.wfile.write(b"Error: Content-Length header is required for POST requests.")
        except json.JSONDecodeError as e:
            print(f"Error: Invalid JSON format in POST request body: {e}")
            self._set_headers(status_code=400, content_type='text/plain') # Bad Request
            self.wfile.write(f"Error: Invalid JSON format. {e}".encode('utf-8'))
        except requests.exceptions.RequestException as e:
            print(f"Error sending request to Slack: {e}")
            self._set_headers(status_code=500, content_type='text/plain')
            self.wfile.write(f"Error connecting to Slack webhook: {e}".encode('utf-8'))
        except Exception as e:
            print(f"An unexpected error occurred: {e}")
            self._set_headers(status_code=500, content_type='text/plain') # Internal Server Error
            self.wfile.write(f"An internal server error occurred: {e}".encode('utf-8'))

# Define the server class.
class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    """Handle requests in a separate thread."""
    allow_reuse_address = True

def run_server(server_class=ThreadedHTTPServer, handler_class=JSONHandler, port=PORT):
    """
    Starts the HTTP server on the specified port.
    """
    server_address = ('', port) # '' means listen on all available interfaces
    httpd = server_class(server_address, handler_class)
    print(f"Starting HTTP server on port {port}...")
    print(f"Listening for POST requests with JSON data from HamAlert.")
    print(f"To test, send a POST request to http://localhost:{port}/ with HamAlert JSON.")
    print("Press Ctrl+C to stop the server.")
    
    try:
        httpd.serve_forever() # Keep the server running indefinitely
    except KeyboardInterrupt:
        print("\nStopping HTTP server...")
        httpd.server_close() # Close the server gracefully

if __name__ == "__main__":
    if os.getenv('PY_ENV') != 'test':
        run_server()
    else:
        print("Running in test environment, server not started.")
