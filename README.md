# FacharbeitDDoSProtectionVersuch
**This repository is part of an experiment I've created for my paper on how Artificial Intelligence can help detect and mitigate DDoS attacks. The finished paper can also be found in this repository.**

## How to setup
1. Start docker container with `buildAndDeploy.sh`
2. Run `node attack.js`
3. Stop docker container and clean up the result data
4. Copy `attacks.csv` and `traffic.csv`into the evaluation folder
5. Create virtial env or enter venv via `source venv/bin/activate` 
6. In venv run `python3 evaluate.py --traffic traffic.csv --attacks attacks.csv` change file names accordingly

## Technologies
- JavaScript
- Express.js
- Node.js
- Python
- Matplotlib

**Also read the Facharbeit_KI_zur_DDoS_Abwehr.pdf for more information on what this project is and why i made it**