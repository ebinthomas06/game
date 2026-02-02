from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit
import random
import math
import uuid

app = Flask(__name__)
app.config['SECRET_KEY'] = 'neon_secret'
socketio = SocketIO(app, cors_allowed_origins="*")

# --- GAME CONFIG ---
MAP_WIDTH = 2000
MAP_HEIGHT = 2000
MAX_FOOD = 100
START_SIZE = 20

# --- STATE ---
players = {}  # {sid: {x, y, radius, color, name, id}}
food = []     # [{x, y, id}, ...]

def generate_food(count):
    for _ in range(count):
        food.append({
            'x': random.randint(0, MAP_WIDTH),
            'y': random.randint(0, MAP_HEIGHT),
            'id': str(uuid.uuid4())
        })

# Initial food spawn
generate_food(MAX_FOOD)

@app.route('/')
def index():
    return render_template('index.html')

@socketio.on('connect')
def handle_connect():
    print(f"Player connected: {request.sid}")
    # Send current food and players to the new guy
    emit('init_game', {'players': players, 'food': food, 'map': {'w': MAP_WIDTH, 'h': MAP_HEIGHT}})

@socketio.on('join_game')
def handle_join(data):
    name = data.get('name', 'Guest')[:10]
    players[request.sid] = {
        'id': request.sid,
        'name': name,
        'x': random.randint(100, MAP_WIDTH-100),
        'y': random.randint(100, MAP_HEIGHT-100),
        'radius': START_SIZE,
        'color': f"hsl({random.randint(0, 360)}, 100%, 50%)" # Neon HSL colors
    }
    emit('update_players', players, broadcast=True)

@socketio.on('move')
def handle_move(data):
    if request.sid not in players: return
    
    p = players[request.sid]
    
    # Update Position (Client sends intended coordinates, we trust but verify bounds)
    # In a pro production game, you would calculate velocity on server to prevent speed hacking.
    # For this demo, we trust the client's new X/Y to ensure smooth movement (no lag jitter).
    p['x'] = max(0, min(MAP_WIDTH, data['x']))
    p['y'] = max(0, min(MAP_HEIGHT, data['y']))
    
    # 1. Check Food Collisions
    eaten_indices = []
    for i, f in enumerate(food):
        dist = math.hypot(p['x'] - f['x'], p['y'] - f['y'])
        if dist < p['radius']:
            eaten_indices.append(i)
            p['radius'] += 1 # Grow slightly
            
    # Remove eaten food and spawn new ones
    if eaten_indices:
        for i in sorted(eaten_indices, reverse=True):
            del food[i]
        
        generate_food(len(eaten_indices))
        # Broadcast event so clients remove food visually
        emit('food_update', food, broadcast=True)
        
    # 2. Check Player Collisions (PvP)
    # Only check if I am bigger than someone else
    for pid, enemy in players.items():
        if pid != request.sid:
            dist = math.hypot(p['x'] - enemy['x'], p['y'] - enemy['y'])
            
            # Rule: Must be 20% bigger to eat someone
            if dist < p['radius'] and p['radius'] > enemy['radius'] * 1.2:
                # EAT THEM
                p['radius'] += enemy['radius'] * 0.5 # Absorb mass
                emit('player_died', {'victim': pid, 'killer': p['name']}, broadcast=True)
                del players[pid]
                break # Can only eat one person per tick

    # Broadcast my new state to everyone
    emit('player_moved', p, broadcast=True)

@socketio.on('disconnect')
def handle_disconnect():
    if request.sid in players:
        del players[request.sid]
        emit('remove_player', request.sid, broadcast=True)

if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)