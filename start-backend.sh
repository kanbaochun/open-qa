docker exec -it openqa-frontend bash

cd /opt

cp -r /tmp/code/open-qa .

rm -rf node_modules/

cp -r /opt/node_modules/ .


npm run dev -- --host 0.0.0.0 --port 8011