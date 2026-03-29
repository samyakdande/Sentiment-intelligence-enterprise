# Build the image
docker build -t tor-armorie .
docker build -t tor-armorie .

docker build --no-cache -t tor-armorie .


# Remove the old Container
docker rm -f scraper-run

# Combined Remove old Container and Run and Mount Currect Directory
docker rm -f scraper-run; docker run -it --name scraper-run -v "${PWD}:/app" tor-armorie


# Run and mount your current directory

# USE THIS:
docker rm -f scraper-run; docker run -it --name scraper-run -u $(id -u):$(id -g) -v "${PWD}:/app" tor-armorie

NOT THIS
docker run -it --name scraper-run -v "${PWD}:/app" tor-armorie
