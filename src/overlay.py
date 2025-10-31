import pygame
import ctypes
import requests
import win32gui
import win32con
import win32api
from collections import deque

# Constants
FPS = 60  # Increased for smoother animations
API_URL = "http://127.0.0.1:5000/get_data"
API_CALL_INTERVAL = 0.1  # Fetch data every 100ms instead of every frame

# F1-style color scheme
BG_COLOR = (20, 20, 30, 230)  # Dark background
TEXT_PRIMARY = (255, 255, 255)  # Pure white for main text
TEXT_SECONDARY = (200, 200, 200)  # Light grey for labels
SECTOR_GREEN = (80, 240, 120)  # Green for personal best / better time
SECTOR_YELLOW = (255, 240, 80)  # Yellow for worse time
BLACK = (0, 0, 0)
SECTOR_BG = (40, 40, 55, 200)  # Background for sector boxes

# Pygame Initialization
pygame.init()

# Get the screen size
screen_width = win32api.GetSystemMetrics(0)
screen_height = win32api.GetSystemMetrics(1)

# Dynamic scaling factor based on screen height
scale_factor = screen_height / 1080  # Assuming 1080p as base

# Calculate the window size and font sizes based on screen resolution
WIDTH = int(700 * scale_factor)
HEIGHT = int(160 * scale_factor)  # Increased height for lap times
PADDING = int(20 * scale_factor)
SECTOR_BOX_WIDTH = int(200 * scale_factor)  # Wider sectors
SECTOR_BOX_HEIGHT = int(80 * scale_factor)
SECTOR_SPACING = int(15 * scale_factor)
SMALL_FONT_SIZE = int(14 * scale_factor)
MEDIUM_FONT_SIZE = int(26 * scale_factor)  # Larger for better readability
LARGE_FONT_SIZE = int(20 * scale_factor)
LAP_TIME_FONT_SIZE = int(18 * scale_factor)

# Pygame setup
screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.NOFRAME)
pygame.display.set_caption("UR2D2 Timing Overlay")

# Use official F1 fonts
try:
    import os
    base_dir = os.path.dirname(os.path.abspath(__file__))
    font_regular_path = os.path.join(base_dir, "../resources/Formula1-Regular_web_0.ttf")
    font_bold_path = os.path.join(base_dir, "../resources/Formula1-Bold_web_0.ttf")
    font_wide_path = os.path.join(base_dir, "../resources/Formula1-Wide_web_0.ttf")

    font_small = pygame.font.Font(font_regular_path, SMALL_FONT_SIZE)
    font_medium = pygame.font.Font(font_bold_path, MEDIUM_FONT_SIZE)
    font_large = pygame.font.Font(font_wide_path, LARGE_FONT_SIZE)
    font_lap_time = pygame.font.Font(font_bold_path, LAP_TIME_FONT_SIZE)
    print("F1 fonts loaded successfully!")
except Exception as e:
    print(f"Could not load F1 fonts: {e}, using default fonts")
    font_small = pygame.font.Font(None, SMALL_FONT_SIZE)
    font_medium = pygame.font.Font(None, MEDIUM_FONT_SIZE)
    font_large = pygame.font.Font(None, LARGE_FONT_SIZE)
    font_lap_time = pygame.font.Font(None, LAP_TIME_FONT_SIZE)

clock = pygame.time.Clock()

# Cache for rendered text surfaces to improve performance
text_cache = {}
last_api_call = 0
cached_data = None
previous_best_sectors = [float('inf')] * 3  # Store previous best times to show improvement
improvement_deltas = [None, None, None]  # Store improvement deltas to display
last_sector_times = [0, 0, 0]  # Track when sector times change to clear improvement display

# Window Configuration
def configure_window():
    hwnd = pygame.display.get_wm_info()["window"]

    # Always on top and transparent
    ctypes.windll.user32.SetWindowLongW(hwnd, -20,
        ctypes.windll.user32.GetWindowLongW(hwnd, -20) | 0x80000 | 0x20)  # WS_EX_LAYERED | WS_EX_TRANSPARENT
    ctypes.windll.user32.SetLayeredWindowAttributes(hwnd, 0, 200, 0x2)  # Transparency

    # Find the Ultimate_Racing_2D_2.exe window
    ur2d2_hwnd = win32gui.FindWindow(None, "Ultimate Racing 2D 2")
    if ur2d2_hwnd:
        rect = win32gui.GetWindowRect(ur2d2_hwnd)
        ur2d2_x = rect[0]
        ur2d2_y = rect[1]
        ur2d2_width = rect[2] - rect[0]
        ur2d2_height = rect[3] - rect[1]

        # Position the overlay window at the bottom left of the Ultimate_Racing_2D_2 window
        overlay_x = ur2d2_x
        overlay_y = ur2d2_y + ur2d2_height - HEIGHT
        win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, overlay_x, overlay_y, 0, 0, win32con.SWP_NOSIZE)
    else:
        # Default position if Ultimate_Racing_2D_2 window is not found
        win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0,
            win32api.GetSystemMetrics(win32con.SM_CYSCREEN) - HEIGHT, 0, 0, win32con.SWP_NOSIZE)

    # Enable fullscreen overlay compatibility
    accent = ctypes.c_int(2)  # ACCENT_ENABLE_TRANSPARENT
    data = ctypes.create_string_buffer(ctypes.sizeof(ctypes.c_int))
    ctypes.memmove(data, ctypes.addressof(accent), ctypes.sizeof(ctypes.c_int))
    ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, data, ctypes.sizeof(data))


configure_window()

def update_overlay_position():
    hwnd = pygame.display.get_wm_info()["window"]
    ur2d2_hwnd = win32gui.FindWindow(None, "Ultimate Racing 2D 2")
    
    if ur2d2_hwnd:
        rect = win32gui.GetWindowRect(ur2d2_hwnd)
        ur2d2_x = rect[0]
        ur2d2_y = rect[1]
        ur2d2_width = rect[2] - rect[0]
        ur2d2_height = rect[3] - rect[1]

        # Recalculate the overlay position
        overlay_x = ur2d2_x
        overlay_y = ur2d2_y + ur2d2_height - HEIGHT
        win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, overlay_x, overlay_y, 0, 0, win32con.SWP_NOSIZE)

# Fetch data from the API with timeout and caching
def fetch_data():
    global last_api_call, cached_data
    current_time = pygame.time.get_ticks() / 1000.0
    
    # Only fetch if enough time has passed
    if current_time - last_api_call < API_CALL_INTERVAL:
        return cached_data
    
    try:
        response = requests.get(API_URL, timeout=0.05)  # 50ms timeout
        cached_data = response.json()
        last_api_call = current_time
        return cached_data
    except (requests.ConnectionError, requests.Timeout):
        return cached_data  # Return last known good data

# Helper to render text with caching
def render_text_cached(text, font, color):
    # Use font size as key instead of font object (fonts aren't hashable)
    font_size = font.get_height()
    cache_key = (text, font_size, color)
    if cache_key not in text_cache:
        text_cache[cache_key] = font.render(text, True, color)
        # Limit cache size
        if len(text_cache) > 200:
            text_cache.clear()
    return text_cache.get(cache_key, font.render(text, True, color))

# Helper to draw text with shadow for better readability
def draw_text_with_shadow(surface, text, font, color, position, shadow_offset=2):
    # Shadow
    shadow = render_text_cached(text, font, (0, 0, 0))
    surface.blit(shadow, (position[0] + shadow_offset, position[1] + shadow_offset))
    # Text
    rendered = render_text_cached(text, font, color)
    surface.blit(rendered, position)
    return rendered.get_size()

# Helper to format time in F1 style (seconds.milliseconds)
def format_time(seconds, show_sign=False):
    if seconds == float("inf") or seconds >= 9999:
        return "-.---"
    
    abs_seconds = abs(seconds)
    sign = ""
    if show_sign:
        if abs_seconds < 0.001:
            return "-.---"
        if seconds > 0:
            sign = "+"
        elif seconds < 0:
            sign = "-"
        # zero delta: no sign
    
    if abs_seconds >= 60:
        minutes = int(abs_seconds // 60)
        secs = abs_seconds % 60
        formatted = f"{minutes}:{secs:06.3f}"
    else:
        formatted = f"{abs_seconds:.3f}"
    return f"{sign}{formatted}"

# Helper to get sector color (simple green/yellow)
def get_sector_color(current, best):
    """
    Simple color scheme for individual racing:
    - Green: Personal best or better
    - Yellow: Worse than personal best
    """
    if current >= float("inf") or best >= float("inf"):
        return TEXT_SECONDARY
    
    # Within 1ms tolerance is considered equal (personal best)
    if current <= best + 0.001:
        return SECTOR_GREEN  # Personal best or better
    else:
        return SECTOR_YELLOW  # Worse than best

# Helper to draw a rounded rectangle
def draw_rounded_rect(surface, color, rect, corner_radius):
    """Draw a rectangle with rounded corners"""
    x, y, width, height = rect
    pygame.draw.rect(surface, color, (x + corner_radius, y, width - 2 * corner_radius, height))
    pygame.draw.rect(surface, color, (x, y + corner_radius, width, height - 2 * corner_radius))
    pygame.draw.circle(surface, color, (x + corner_radius, y + corner_radius), corner_radius)
    pygame.draw.circle(surface, color, (x + width - corner_radius, y + corner_radius), corner_radius)
    pygame.draw.circle(surface, color, (x + corner_radius, y + height - corner_radius), corner_radius)
    pygame.draw.circle(surface, color, (x + width - corner_radius, y + height - corner_radius), corner_radius)

# Draw F1-style overlay (sectors only)
def draw_overlay(surface, data):
    global previous_best_sectors, improvement_deltas, last_sector_times
    
    if not data:
        draw_text_with_shadow(surface, "WAITING FOR DATA...", font_medium, TEXT_SECONDARY, 
                            (PADDING, PADDING))
        return
    
    # Three sector boxes (F1 style)
    y_pos = PADDING
    sector_times = data.get('sector_times', [0, 0, 0])
    best_sector_times = data.get('best_sector_times', [float('inf')] * 3)
    
    # Ensure we always have exactly 3 sectors
    while len(sector_times) < 3:
        sector_times.append(0)
    while len(best_sector_times) < 3:
        best_sector_times.append(float('inf'))
    
    x_offset = PADDING
    
    for i in range(3):  # Always 3 sectors
        sector_time = sector_times[i] if i < len(sector_times) else 0
        best_time = best_sector_times[i] if i < len(best_sector_times) else float('inf')
        prev_best = previous_best_sectors[i]
        
        # Debug: Check if we need to initialize previous best
        if prev_best >= float("inf") and best_time < float("inf"):
            previous_best_sectors[i] = best_time
            prev_best = best_time
        
        # Draw sector box background
        box_rect = (x_offset, y_pos, SECTOR_BOX_WIDTH, SECTOR_BOX_HEIGHT)
        draw_rounded_rect(surface, SECTOR_BG, box_rect, int(8 * scale_factor))
        
        # Sector label
        sector_label = f"SECTOR {i+1}"
        label_y = y_pos + int(10 * scale_factor)
        draw_text_with_shadow(surface, sector_label, font_small, TEXT_SECONDARY, 
                            (x_offset + int(12 * scale_factor), label_y))
        
        # Sector time with F1 color coding
        time_y = y_pos + int(32 * scale_factor)
        if sector_time > 0 and sector_time < float("inf"):
            time_text = format_time(sector_time)
            color = get_sector_color(sector_time, best_time)
            draw_text_with_shadow(surface, time_text, font_medium, color, 
                                (x_offset + int(12 * scale_factor), time_y))
            
            # Check if sector time has changed (new lap started for this sector)
            if sector_time != last_sector_times[i] and sector_time > 0:
                # Sector was updated, clear improvement delta for this sector
                if improvement_deltas[i] is not None:
                    improvement_deltas[i] = None
                last_sector_times[i] = sector_time
            
            # Check if this is a new personal best
            if best_time < prev_best and prev_best < float("inf"):
                # New personal best! Store the improvement
                delta = best_time - prev_best
                improvement_deltas[i] = delta
                previous_best_sectors[i] = best_time
                print(f"Sector {i+1} improvement detected: {delta:.3f}s")  # Debug
            
            # Display delta
            delta_x = x_offset + int(120 * scale_factor)
            # If sector time >= 60s, move delta to same altitude as best time
            if sector_time >= 60:
                delta_y = time_y + int(28 * scale_factor)  # Same as best time
            else:
                delta_y = time_y + int(5 * scale_factor)

            # Show improvement delta if we have one stored
            if improvement_deltas[i] is not None:
                # Show improvement delta (green) until next sector update
                delta_text = format_time(improvement_deltas[i], show_sign=True)
                draw_text_with_shadow(surface, delta_text, font_small, SECTOR_GREEN,
                                    (delta_x, delta_y))
            elif best_time < float("inf"):
                # Show normal delta compared to best
                delta = sector_time - best_time
                if abs(delta) > 0.001:  # Only show if meaningful difference
                    delta_text = format_time(delta, show_sign=True)
                    delta_color = SECTOR_YELLOW if delta > 0 else SECTOR_GREEN
                    draw_text_with_shadow(surface, delta_text, font_small, delta_color,
                                        (delta_x, delta_y))
            
            # Show best time below
            best_text = f"Best: {format_time(best_time)}" if best_time < float("inf") else "Best: -.---"
            draw_text_with_shadow(surface, best_text, font_small, TEXT_SECONDARY,
                                (x_offset + int(12 * scale_factor), time_y + int(28 * scale_factor)))
        else:
            # No sector time yet
            draw_text_with_shadow(surface, "-.---", font_medium, TEXT_SECONDARY, 
                                (x_offset + int(12 * scale_factor), time_y))
            # Still show best time if we have one
            if best_time < float("inf"):
                best_text = f"Best: {format_time(best_time)}"
                draw_text_with_shadow(surface, best_text, font_small, TEXT_SECONDARY,
                                    (x_offset + int(12 * scale_factor), time_y + int(28 * scale_factor)))
            
            # Initialize previous best if this is the first time
            if prev_best >= float("inf") and best_time < float("inf"):
                previous_best_sectors[i] = best_time
        
        x_offset += SECTOR_BOX_WIDTH + SECTOR_SPACING
    
    # Bottom section: Last lap time and best lap time
    y_pos = HEIGHT - int(35 * scale_factor)
    
    # Last lap time (left side)
    last_lap_time = data.get('last_lap_time', 0)
    if last_lap_time > 0:
        last_text = f"LAST: {format_time(last_lap_time)}"
        draw_text_with_shadow(surface, last_text, font_lap_time, TEXT_PRIMARY, (PADDING, y_pos))
    
    # Best lap time (right side)
    best_lap = data.get('best_lap_time', float('inf'))
    if best_lap < float("inf"):
        best_text = f"BEST: {format_time(best_lap)}"
        # Calculate position to align right
        text_width = len(best_text) * int(11 * scale_factor)  # Approximate width
        best_x = WIDTH - PADDING - text_width
        draw_text_with_shadow(surface, best_text, font_lap_time, SECTOR_GREEN, (best_x, y_pos))

# Main Loop
def main():
    running = True
    
    # Create a persistent surface for the overlay to avoid recreating each frame
    overlay_surface = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    
    print("Overlay started. Press ESC to exit.")
    
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
                running = False

        # Clear surfaces
        screen.fill(BLACK)
        overlay_surface.fill(BG_COLOR)

        # # Update overlay position
        # update_overlay_position()
        
        # Fetch data and render overlay (data fetch is now throttled internally)
        data = fetch_data()
        draw_overlay(overlay_surface, data)
        
        # Blit overlay to screen
        screen.blit(overlay_surface, (0, 0))
        
        pygame.display.flip()
        clock.tick(FPS)

    pygame.quit()
    print("Overlay closed.")

if __name__ == "__main__":
    main()
