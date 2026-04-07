# RNS Speed Test

Simple project for running speed-tests over reticulum network.

This is pretty barebones at the moment, its not really intended for public usage.

Feel free to post issues/PRs etc, if there's enough interest I'll put in the work to make it better.

## Setup

Setup using `uv`, so that is the easiest way to get running after a git clone. There's no pypi entry for this.

## Usage

I've created 2 example scripts:
 - `run_client.py`: example for using a client
 - `run_server.py`: example for using a server

## How it's working

The `Server` class creates an individual handler for every client that connects. There's no explicit threading, just using callbacks, so there is a bit of fighting over the GIL when more than 1 client connects.

When the client connects to the server, it has two options. To request an "upload-test", all it needs to do is announce a resource over the link. The server will decide whether to accept it or not. Whenever the server sends any regular packet, this is a server rejection, probably because the size is too large. However, if it accepts it, it will begin the transfer of the resource.

To request a "download-test", the client sends a regular packet with bytes encoding the number of bytes that it wants to test on the download. Again, the server can reject this, otherwise it will create a resource which the client must accept.

The client functions to perform these tests return the time it takes for the operations to complete in seconds. Then you can do what you want with that. It does not need to close the connection though, and you can continue to perform network speed tests.
