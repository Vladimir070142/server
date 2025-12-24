import zmq
import json
import matplotlib.pyplot as plt
import psycopg2
import numpy as np
import time

last_update_time = 0
update_interval = 20

conn = psycopg2.connect(dbname="test_db", host="localhost", user="postgres", password="070142", port="5432")
cursor = conn.cursor()

context = zmq.Context()
socket = context.socket(zmq.REP)
socket.bind("tcp://*:2222")

print("Start server")

plt.ion()
fig, ax = plt.subplots(figsize=(10, 6))

scatter_plot = ax.scatter([], [], c=[], cmap='RdYlGn_r', s=50, alpha=0.8,
                          edgecolors='black', linewidth=0.5, vmin=0, vmax=1)
cbar = plt.colorbar(scatter_plot, ax=ax)
cbar.set_label('RSRP (дБм)')
cbar.set_ticks([0, 0.5, 1])
cbar.set_ticklabels(['-125 (плохо)', '-97.5', '-70 (отлично)'])

ax.set_xlabel('Долгота')
ax.set_ylabel('Широта')
ax.set_title('Траектория движения с уровнем сигнала')
ax.grid(True, alpha=0.3)

while True:
    try:
        message_bytes = socket.recv()
        message_text = message_bytes.decode('utf-8').strip()
        
        if message_text:
            print(f"Message Recv: {len(message_text)}")
            valid_objects = []
            for line in message_text.splitlines():
                line = line.strip()
                if not line:
                    continue
                    
                try:
                    obj = json.loads(line)
                    valid_objects.append(obj)
                except:
                    pass
            
            for obj in valid_objects:
                location = obj.get('location', {})
                network = obj.get('network', {})
                
                lat = location.get('output_latitude')
                lon = location.get('output_longitude')
                alt = location.get('output_altitude')
                timestamp = location.get('output_Current_time')
                
                cellID = network.get('cellID')
                pci = network.get('pci')
                rsrp = network.get('rsrp')
                bandwidth = network.get('band')
                rsrq = network.get('rsrq')
                
                try:
                    cursor.execute("SELECT timestamp FROM user_equipment ORDER BY id DESC LIMIT 1")
                    get_last_time = cursor.fetchone()
                    if get_last_time:
                        last_time = get_last_time[0]
                        if last_time <= timestamp:
                            print(f"last db time: {last_time}")
                            cursor.execute(f"""INSERT INTO user_equipment 
                                        (cellid, pci, rsrp, band, rsrq, lat, lon, alt, timestamp) 
                                        values ({cellID}, {pci}, {rsrp}, {bandwidth}, {rsrq}, {lat}, {lon}, {alt}, {timestamp})""") 
                            conn.commit()
                            print(f"Location: {lat}, {lon} | Altitude: {alt} | Time: {timestamp}")
                            print(f"Network: CellID: {cellID} | pci: {pci} | rsrp: {rsrp} | bandwidth: {bandwidth} | rsrq: {rsrq}")
                        else:
                            print("This data is already in DB")
                            
                    else:
                        print("db is empty. Wait for data")
                        cursor.execute(f"""INSERT INTO user_equipment 
                                        (cellid, pci, rsrp, band, rsrq, lat, lon, alt, timestamp)
                                        values ({cellID}, {pci}, {rsrp}, {bandwidth}, {rsrq}, {lat}, {lon}, {alt}, {time})""") 
                        conn.commit()
                except Exception as db_err:
                    print(f"Ошибка БД: {db_err}")
                    conn.rollback()
            
            current_time = time.time()
            if current_time - last_update_time >= update_interval:
                cursor.execute("SELECT Lon, Lat, rsrp FROM user_equipment")
                data = cursor.fetchall()
                
                if data:
                    lons = [row[0] for row in data]
                    lats = [row[1] for row in data]
                    rsrp_values = [row[2] for row in data]
                    
                    rsrp_norm = []
                    for rsrp_val in rsrp_values:
                        norm_val = (rsrp_val + 140) / 90
                        norm_val = max(0, min(1, norm_val))
                        rsrp_norm.append(norm_val)
                    
                    scatter_plot.set_offsets(np.column_stack([lons, lats]))
                    scatter_plot.set_array(np.array(rsrp_norm))
                    
                    if lons and lats:
                        # ax.set_xlim(min(lons) - 0.001, max(lons) + 0.001)
                        ax.set_xlim(min(lons), max(lons))
                        ax.set_ylim(min(lats), max(lats))
                    
                    plt.draw()
                    plt.pause(0.1)
            
            socket.send_string("success")
            
    except KeyboardInterrupt:
        print("Сервер остановлен")
        break
    except Exception as e:
        print(f"Ошибка: {e}")
        try:
            socket.send_string("error")
        except:
            pass

cursor.close()
conn.close()