## New Features

-   Add a turn counter to track the number of turns that have passed since starting
-   When a token is selected, the token's info and stats should be displayed somewhere on the screen. The sidebar might be a good place, so it doesn't get in the way of the map.

## Issues

-   The tank, soldier, etc... buttons don't allow you to spawn enemies during the spawn phase - we need to enable all buttons that are available to the player during spawn to allow enemy spawning.
-   Movement needs to be tracked. Right now, a single token can be moved multiple times per turn, exceeding the allowable number of tiles it should be able to move per turn.
-   Zoom in and out works, but if there is a way to pan to center the map on a different location, it isn't obvious - either fix this or add instructions for how to pan and zoom to the README. Zooming in with the center at the cursor will fix this if there isn't a better way to fix this.
-   There is no way to spawn new DNA towers or to level them up