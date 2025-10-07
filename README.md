1. Start docker container with `buildAndDeploy.sh`
2. Run `node attack.js`
3. Stop docker container and clean up the result data
4. Copy `attacks.csv` and `traffic.csv`into the evaluation folder
5. Create virtial env or enter venv via `source venv/bin/activate` 
6. In venv run `python3 evaluate.py --traffic traffic.csv --attacks attacks.csv` change file names accordingly