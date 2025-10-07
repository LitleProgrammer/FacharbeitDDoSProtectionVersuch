echo "Simulating normal traffic..."
wrk -t1 -c1 -d15s "http://localhost:3000/ping" &
  PID=$!; wait $PID

echo "Starting attack..."
curl -s -X POST "http://localhost:3000/attack/start"
wrk -t10 -c2000 -d15s "http://localhost:3000/ping" &
  PID=$!; wait $PID

echo "Stopping attack..."
curl -s -X POST "http://localhost:3000/attack/end"

echo "Simulating normal traffic..."
wrk -t1 -c2 -d15s "http://localhost:3000/ping"